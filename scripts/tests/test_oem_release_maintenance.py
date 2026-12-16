"""Actual release transport and shared CGI, isolated filesystem/ACL/installer fixtures.

No actual release approval, router or flash operations occur.
"""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest

ROOT=Path(__file__).resolve().parents[2]
GATE=ROOT/"rebuild/oem-updated/backend/release-maintenance.sh"
CGI=ROOT/"rebuild/veci-v2/packages/veci-v2-ui/files/www/cgi-bin/veci2-verify"
BOOT="12345678-1234-1234-1234-123456789abc"
SESSION="a"*32
IMAGE=b"OEM release fixture only"
SHA=hashlib.sha256(IMAGE).hexdigest()
TAG="oem-approved-test"
ASSET="oem-approved.bin"

class ReleaseMaintenance(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d=Path(tmp.name)
        d=self.d
        self.files={"board":"zbtlink,zbt-we5927\n","boot":BOOT+"\n",
            "mtd":'mtd3: 007a0000 00010000 "firmware"\nmtd5: 00200000 00010000 "rootfs_data"\n',
            "mounts":"/dev/mtdblock5 /overlay jffs2 rw,noatime 0 0\n","policy":"manual\n",
            "fixture":IMAGE,"admin":b""}
        for n,v in self.files.items():
            (d/n).write_bytes(v if isinstance(v,bytes) else v.encode())
        self.command("ubus",'''if [ "$*" = "-t 5 call system reboot {}" ]; then echo reboot >> "$LOG"; exit 0; fi
case "$*" in
  *'"function":"factoryReset"'*) printf '{"access":%s}\n' "$RESET_ALLOWED";;
  *'"function":"apply"'*) printf '{"access":%s}\n' "$APPLY_ALLOWED";;
  *) printf '{"access":%s}\n' "$READ_ALLOWED";;
esac''')
        self.command("factoryreset",'''[ "$*" = "-y" ] || exit 99
echo erase >> "$LOG"
exit "$ERASE_RC"''')
        self.command("installer",'''cp "$1" "$INSTALLED"
echo install >> "$LOG"''')
        self.command("verify",'''[ "$(sha256sum "$1" | cut -d' ' -f1)" = "$2" ]''')
        self.command("uclient-fetch",'''[ "$*" = "-q -O - https://github.com/aicoach-alpha/zbt-we5927-openwrt/releases/download/oem-approved-test/oem-approved.bin" ] || exit 99
cat "$FIXTURE"''')
        self.command("logger",":")
        self.command("sync",":")
        p=d/"jsonfilter"
        p.write_text('''#!/usr/bin/env python3
import json,sys
try:
    x=json.load(sys.stdin)
    v=x[sys.argv[sys.argv.index("-e")+1][2:]]
    print(str(v).lower() if isinstance(v,bool) else v)
except (ValueError,KeyError,IndexError):sys.exit(1)
''')
        p.chmod(0o700)
        for cmd in ("head","dd","timeout"):
            (d/cmd).symlink_to(shutil.which("busybox"))
        redirects={
            "/tmp/sysinfo/board_name":"board","/proc/sys/kernel/random/boot_id":"boot",
            "/proc/mtd":"mtd","/proc/mounts":"mounts","/sbin/factoryreset":"factoryreset",
            "/rom/etc/oem-maintenance-upgrade-approved":"upgrade-release",
            "/rom/etc/oem-maintenance-reset-approved":"reset-release",
            "/usr/libexec/veci2-verify-image":"verify","/usr/libexec/rpcd/veci.v2.system":"admin",
            "/var/run/veci2-restore.action.lock":"restore.lock",
            "/var/run/veci2-reboot-requested":"reboot-pending",
            "/etc/veci2-update-policy":"policy","/usr/libexec/oem-updated/shared-verify":"shared",
            "/var/run/veci2-upgrade.receipt":"receipt","/sbin/sysupgrade":"installer",
            "/tmp/veci2-upload.XXXXXX":"upload.XXXXXX"}
        def isolated(source):
            s=source.read_text()
            for real,name in redirects.items():s=s.replace(real,str(d/name))
            return s
        self.command("gateway",isolated(GATE))
        self.command("shared",isolated(CGI))
        self.env=dict(os.environ,PATH=f"{d}:{os.environ['PATH']}",HTTPS="on",
            HTTP_X_OEM_SESSION=SESSION,READ_ALLOWED="true",RESET_ALLOWED="true",APPLY_ALLOWED="true",
            ERASE_RC="0",LOG=str(d/"calls"),INSTALLED=str(d/"installed"),FIXTURE=str(d/"fixture"))
    def command(self,name,body):
        p=self.d/name;p.write_text("#!/bin/sh\n"+body+"\n");p.chmod(0o700)
    def allow_upgrade(self):
        (self.d/"upgrade-release").write_text(f"WE5927_OEM_UPGRADE_ACCEPTED_V1 {SHA} {len(IMAGE)} {TAG} {ASSET}\n")
    def allow_reset(self):
        (self.d/"reset-release").write_text("WE5927_OEM_RESET_RECOVERY_DEFAULTS_ACCEPTED_V1\n")
    def request(self,q,body=b"",method="POST",content_type="application/octet-stream",**overrides):
        env=dict(self.env,QUERY_STRING=q,REQUEST_METHOD=method,CONTENT_TYPE=content_type,
                 CONTENT_LENGTH=str(len(body)),**overrides)
        p=subprocess.run(["busybox","ash",str(self.d/"gateway")],env=env,input=body,
                         capture_output=True,timeout=12)
        self.assertEqual(p.returncode,0,p.stderr)
        return json.loads(p.stdout.split(b"\r\n\r\n")[1])
    def reset(self,boot=BOOT,confirmation="ERASE_WE5927_CONFIGURATION",**kw):
        body=json.dumps({"boot_id":boot,"confirmation":confirmation}).encode()
        return self.request("reset",body,content_type="application/json",**kw)
    def upgrade(self,q,ticket="",digest=SHA,session=SESSION,tag=TAG,asset=ASSET,**kw):
        payload=f"{len(IMAGE)}\n{tag}\n{asset}\n".encode() if q.startswith("ota") else IMAGE
        return self.request(q,(session+digest+ticket).encode()+payload,**kw)
    def calls(self):
        p=self.d/"calls"
        return p.read_text().splitlines() if p.exists() else []
    def wait_calls(self,expected):
        for _ in range(100):
            if self.calls()==expected:return
            time.sleep(.05)
        self.assertEqual(self.calls(),expected)
    def test_development_never_mints_ticket_or_resets(self):
        s=self.request("status",method="GET")
        self.assertFalse(s["upgrade_release_available"])
        self.assertFalse(s["reset_release_available"])
        self.assertEqual(self.upgrade("manual-verify")["error"],"release_acceptance_required")
        self.assertEqual(self.reset()["error"],"release_acceptance_required")
        self.assertFalse((self.d/"receipt").exists())
        self.assertEqual(self.calls(),[])
    def test_exact_manual_and_ota_release_binding(self):
        self.allow_upgrade()
        status=self.request("status",method="GET")
        self.assertEqual(status["release"],{"sha256":SHA,"size":len(IMAGE),"tag":TAG,"asset":ASSET})
        for verify,apply in (("manual-verify","manual-apply"),("ota-verify","ota-apply")):
            self.assertEqual(self.upgrade(verify,digest="b"*64)["error"],"access_denied")
            self.assertEqual(self.upgrade(verify,session="b"*32)["error"],"access_denied")
            if verify.startswith("ota"):
                self.assertEqual(self.upgrade(verify,tag="wrong-release")["error"],"access_denied")
                self.assertEqual(self.upgrade(verify,asset="wrong.bin")["error"],"access_denied")
            ticket=self.upgrade(verify)["ticket"]
            self.assertEqual(self.upgrade(apply,ticket,APPLY_ALLOWED="false")["error"],"access_denied")
            with (self.d/"restore.lock").open("w") as lock:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                self.assertEqual(self.upgrade(apply,ticket)["error"],"maintenance_busy")
            self.assertTrue(self.upgrade(apply,ticket)["accepted"])
            expected=["install"] if verify.startswith("manual") else ["install","install"]
            self.wait_calls(expected)
            self.assertEqual((self.d/"installed").read_bytes(),IMAGE)
            self.assertEqual(self.upgrade(apply,ticket)["error"],"verification_expired_or_replaced")
    def test_upgrade_policy_and_bad_rom_metadata(self):
        self.allow_upgrade()
        (self.d/"policy").write_text("verify_only\n")
        self.assertEqual(self.upgrade("ota-verify")["error"],"release_acceptance_required")
        (self.d/"policy").write_text("manual\n")
        (self.d/"upgrade-release").write_text("WE5927_OEM_UPGRADE_ACCEPTED_V1 "+SHA+" "+str(len(IMAGE))+" ../bad image.bin\n")
        self.assertEqual(self.upgrade("manual-verify")["error"],"release_acceptance_required")
        self.assertEqual(self.calls(),[])
    def test_reset_denials_and_exact_execution(self):
        self.allow_reset()
        self.assertEqual(self.reset(RESET_ALLOWED="false")["error"],"access_denied")
        self.assertEqual(self.reset(boot="bad")["error"],"invalid_request")
        self.assertEqual(self.reset(confirmation="no")["error"],"invalid_request")
        (self.d/"mounts").write_text("/dev/mtdblock6 /overlay jffs2 rw 0 0\n")
        self.assertEqual(self.reset()["error"],"release_acceptance_required")
        (self.d/"mounts").write_text(self.files["mounts"])
        (self.d/"mtd").write_text(self.files["mtd"]+'mtd6: 00200000 00010000 "rootfs_data"\n')
        self.assertEqual(self.reset()["error"],"release_acceptance_required")
        (self.d/"mtd").write_text(self.files["mtd"])
        with (self.d/"verify").open("r") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            self.assertEqual(self.reset()["error"],"maintenance_busy")
        with (self.d/"restore.lock").open("w") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            self.assertEqual(self.reset()["error"],"maintenance_busy")
        self.assertEqual(self.calls(),[])
        out=self.reset()
        self.assertTrue(out["accepted"])
        self.assertFalse(out["reset_verified"])
        self.wait_calls(["erase","reboot"])
        self.assertEqual(self.reset()["error"],"maintenance_busy")
    def test_reset_failure_never_reboots_or_retries(self):
        self.allow_reset()
        self.assertTrue(self.reset(ERASE_RC="1")["accepted"])
        self.wait_calls(["erase"])
        self.assertEqual(self.reset()["error"],"maintenance_busy")
        self.assertEqual(self.calls(),["erase"])
