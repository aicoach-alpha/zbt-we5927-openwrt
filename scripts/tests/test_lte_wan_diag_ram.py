"""Offline checks: sanitized PDP logs, bounded RAM, no flash writes."""
import os, subprocess, tempfile, unittest
from pathlib import Path
from test_lte_attached_egress_recovery import fn

class WanDiagRam(unittest.TestCase):
    def invoke(self, mode="normal", invalid_dir=False, filled=False, classification="icmp_and_https_failed"):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); history=root/"history"; log=root/"syslog"
            if invalid_dir: history.symlink_to(root/"missing")
            elif filled:
                history.mkdir(mode=0o700)
                (history/"events.csv").write_text("epoch,monotonic,classification,action,attached,cid1_active\n"+"".join(f"{i},0,old,hold,1,1\n" for i in range(128)))
            env={**os.environ,"MODE":mode}
            stubs=f"""
TAG=we5927-lte
logger() {{ printf '%s\\n' "$*" >> '{log}'; }}
at() {{
 case "$1" in
   'AT+CGATT?') printf '+CGATT: 1\\r\\n';;
   'AT+CGACT?') printf '+CGACT: 11,0\\r\\n+CGACT: 1, 1\\r\\n';;
   *) return 99;;
 esac
 case "$MODE" in error) return 1;; conflicting) printf '+CGATT: 0\\r\\n+CGACT: 1,0\\r\\n';; esac
}}
stat() {{ if [ "$2" = '%u:%a' ]; then printf '0:700\\n'; else command stat "$@"; fi; }}
"""
            body=fn("wan_pdp_value")+fn("wan_pdp_diag")+fn("wan_diag_event").replace("/tmp/veci-wan-diag",str(history))
            r=subprocess.run(["sh","-c",stubs+body+f"\nwan_diag_event {classification} observe_local_path\n"],env=env,capture_output=True,text=True,timeout=6,check=True)
            return log.read_text(), (history/"events.csv").read_text() if (history/"events.csv").is_file() else ""
    def test_missing_directory_created_and_pdp_sanitized(self):
        log,data=self.invoke()
        self.assertIn("attached=1 cid1_active=1",log)
        self.assertTrue(data.strip().endswith(",1,1"))
        self.assertNotIn("+CGACT",log+data)
    def test_failed_or_conflicting_at_is_unknown(self):
        for mode in ("error","conflicting"):
            log,data=self.invoke(mode=mode)
            self.assertIn("attached=unknown cid1_active=unknown",log)
            self.assertTrue(data.strip().endswith(",unknown,unknown"))
    def test_fallback_without_usable_ram_directory(self):
        log,data=self.invoke(invalid_dir=True)
        self.assertIn("attached=1 cid1_active=1",log)
        self.assertIn("RAM history unavailable",log)
        self.assertEqual(data,"")
    def test_ram_history_bounded(self):
        _,data=self.invoke(filled=True)
        lines=data.splitlines()
        self.assertEqual(len(lines),129)
        self.assertTrue(lines[1].startswith("1,"))
        self.assertTrue(lines[-1].endswith(",1,1"))
    def test_https_success_does_not_require_modem_probe(self):
        log,data=self.invoke(classification="icmp_failed_https_ok")
        self.assertIn("attached=unknown cid1_active=unknown",log)
        self.assertTrue(data.strip().endswith(",unknown,unknown"))
