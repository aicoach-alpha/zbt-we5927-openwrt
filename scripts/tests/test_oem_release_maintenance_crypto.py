"""Real signature verification with historical withdrawn fixture; never flash."""
import hashlib,json,os
from pathlib import Path
from unittest import TestCase,skipUnless
import test_oem_release_maintenance as fixtures
from test_oem_release_maintenance import ROOT,SESSION,TAG,ASSET
# Reuse the isolated test setup without collecting its mock-only tests twice.
@skipUnless(os.getenv("VECI_TEST_SIGNED_IMAGE"),"pinned historical signed fixture required")
class ReleaseMaintenanceCrypto(TestCase):
    def test_signed_manual_and_ota_with_mock_installer(self):
        harness=fixtures.ReleaseMaintenance("test_exact_manual_and_ota_release_binding")
        self.addCleanup(harness.doCleanups)
        harness.setUp()
        d=harness.d
        image=Path(os.environ["VECI_TEST_SIGNED_IMAGE"]).read_bytes()
        digest=hashlib.sha256(image).hexdigest()
        self.assertEqual(digest,"c50f0be70418c9519f4800be6bddd59e70e84c86e60b401b45f48a8d2dda926b")
        key=Path(os.environ["VECI_TEST_PUBLIC_KEY"]).read_bytes()
        self.assertEqual(hashlib.sha256(key).hexdigest(),"ac67651a0f3a55449aea44b76040329d95374e570c0690490d8ce94f2c61d220")
        (d/"keys").mkdir()
        (d/"keys/1d8759d36251c36c").write_bytes(key)
        code=(ROOT/"rebuild/veci-v2/packages/veci-v2-runtime/veci2-verify-image").read_text()
        for old,new in (("/tmp/sysinfo/board_name",str(d/"board")),("/proc/mtd",str(d/"mtd")),("/etc/opkg/keys/1d8759d36251c36c",str(d/"keys/1d8759d36251c36c")),("/tmp/veci-verify.XXXXXX",str(d/"crypto.XXXXXX"))):
            self.assertIn(old,code);code=code.replace(old,new)
        harness.command("verify",code)
        harness.command("sysupgrade",'[ "$#" = 2 ] && [ "$1" = "-T" ] && [ -f "$2" ] || exit 99')
        j=d/"jsonfilter"
        j.write_text("""#!/usr/bin/env python3
import json,sys
a=sys.argv[1:]
try:
 x=json.load(open(a[a.index('-i')+1])) if '-i' in a else json.load(sys.stdin)
 k=a[a.index('-e')+1]
 if k=='@.supported_devices[*]':print(*x['supported_devices'],sep='\\n')
 else:
  for part in k[2:].split('.'):x=x[part]
  print(str(x).lower() if isinstance(x,bool) else x)
except (KeyError,ValueError,IndexError):sys.exit(1)
""")
        (d/"fixture").write_bytes(image)
        def approval(sha):
            (d/"upgrade-release").write_text(f"WE5927_OEM_UPGRADE_ACCEPTED_V1 {sha} {len(image)} {TAG} {ASSET}\n")
        def call(route,payload,sha,ticket=""):
            return harness.request(route,(SESSION+sha+ticket).encode()+payload)
        approval(digest)
        for i,(verify,apply,payload) in enumerate((("manual-verify","manual-apply",image),("ota-verify","ota-apply",f"{len(image)}\n{TAG}\n{ASSET}\n".encode())),1):
            reply=call(verify,payload,digest)
            self.assertTrue(reply["verified"],reply)
            self.assertTrue(reply["install_allowed"])
            self.assertTrue(call(apply,payload,digest,reply["ticket"])["accepted"])
            harness.wait_calls(["install"]*i)
            self.assertEqual((d/"installed").read_bytes(),image)
            self.assertEqual(call(apply,payload,digest,reply["ticket"])["error"],"verification_expired_or_replaced")
        altered=bytearray(image);altered[128]^=1
        bad=hashlib.sha256(altered).hexdigest()
        approval(bad)
        self.assertEqual(call("manual-verify",bytes(altered),bad)["error"],"signature_failed")
        self.assertEqual(harness.calls(),["install","install"])
        print("REAL_RELEASE_MANUAL_OTA_CRYPTO=PASS; TAMPER_REJECTED=PASS; INSTALLER=MOCK_ONLY; FLASH=NOT_RUN",flush=True)
