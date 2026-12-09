"""Isolated OEM upload boundary; optional real signed artifact, never actual sysupgrade."""
import hashlib,json,os,shutil,subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/"rebuild/oem-updated"
R=ROOT/"rebuild/veci-v2/packages/veci-v2-runtime"
CGI=ROOT/"rebuild/veci-v2/packages/veci-v2-ui/files/www/cgi-bin/veci2-verify"
# Exact laboratory artifacts only; never accept a digest supplied by the caller.
SIGNED_CANDIDATES={
 # Historical withdrawn LAB asset independently verified with pinned trust; fixture only.
 "c50f0be70418c9519f4800be6bddd59e70e84c86e60b401b45f48a8d2dda926b":"f62bed7b8cfa51cfb95ad37f9bfb7db7b02779cd",
 "283c11e1bc7b2d5838c4b4a61fba388fd5abcf5c6349e2d50c221e2096532650":"f62bed7b8cfa51cfb95ad37f9bfb7db7b02779cd",
 "0bd59f6f45172fcf5d5defbbfde9c3be605fa3bcf601b20b0bd475263220af81":"37466405e192088b1b1d1f0d2884f72c5209e0d9",
 "1628dcd0f93c0154c7ce7e475cab5dbe2c355280c50141af2c8c7e71c38118ee":"1c874bcaf2f291e51283cbc630d399abeec7bde1",
 "e27ee4782bc4cb8dc687ebf9c8b5623181f3eccab72c8f97af32bec3fec0f598":"29f3a41979fab5bd0ebd4cebdedc00bbd591deb7",
 "785b3c324904981311cd4bd81010449fc87d5bc9c220762de65ece56262936ed":"b4178c6832c9fa9c43d1d1d8c588087c071865f2",
}
class OemUpload(unittest.TestCase):
 def test_positive_verify_only_and_denials(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=Path(tmp)
   def command(name,body):
    p=d/name;p.write_text("#!/bin/sh\n"+body+"\n");p.chmod(0o700)
   real=os.environ.get("VECI_TEST_SIGNED_IMAGE")
   if real:
    data=Path(real).read_bytes();digest=hashlib.sha256(data).hexdigest()
    self.assertIn(digest,SIGNED_CANDIDATES)
    key=Path(os.environ["VECI_TEST_PUBLIC_KEY"]).read_bytes()
    self.assertEqual(hashlib.sha256(key).hexdigest(),"ac67651a0f3a55449aea44b76040329d95374e570c0690490d8ce94f2c61d220")
    (d/"keys").mkdir();(d/"keys/1d8759d36251c36c").write_bytes(key)
    (d/"board").write_text("zbtlink,zbt-we5927\n")
    (d/"mtd").write_text('mtd3: 007a0000 00010000 "firmware"\n')
    code=(R/"veci2-verify-image").read_text()
    for old,new in (("/tmp/sysinfo/board_name",str(d/"board")),("/proc/mtd",str(d/"mtd")),("/etc/opkg/keys/1d8759d36251c36c",str(d/"keys/1d8759d36251c36c")),("/tmp/veci-verify.XXXXXX",str(d/"crypto.XXXXXX"))):
     code=code.replace(old,new)
    command("verify",code)
   else:
    data=b"OEM fixture only\x00\xff"
    command("verify",'[ "$(sha256sum "$1" | cut -d" " -f1)" = "$2" ]')
   command("sysupgrade",'[ "$#" = 2 ] && [ "$1" = "-T" ] && [ -f "$2" ] || exit 99\nprintf "fixture test only\\n" >> "$TEST_LOG"')
   command("installer",'printf "forbidden install\\n" >> "$INSTALL_LOG"; exit 99')
   command("ubus",'printf \'{"access":%s}\' "$ALLOW"')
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
""");j.chmod(0o700)
   for a in ("head","dd","timeout"):
    (d/a).symlink_to(shutil.which("busybox"))
   code=CGI.read_text()
   for old,new in (("/sbin/sysupgrade",str(d/"installer")),("/usr/libexec/veci2-verify-image",str(d/"verify")),("/etc/veci2-update-policy",str(d/"policy")),("/var/run/veci2-upgrade.receipt",str(d/"receipt")),("/var/run/veci2-reboot-requested",str(d/"reboot-pending")),("/tmp/veci2-upload.XXXXXX",str(d/"upload.XXXXXX"))):
    code=code.replace(old,new)
   command("shared",code)
   command("wrapper",(BASE/"backend/verify-only.sh").read_text().replace("/usr/libexec/oem-updated/shared-verify",str(d/"shared")))
   def call(payload=data,query="",**kw):
    digest=hashlib.sha256(payload).hexdigest()
    body=("a"*32+digest).encode()+payload
    env=dict(os.environ,PATH=str(d)+":"+os.environ["PATH"],HTTPS="on",REQUEST_METHOD="POST",CONTENT_TYPE="application/octet-stream",CONTENT_LENGTH=str(len(body)),QUERY_STRING=query,ALLOW="true",TEST_LOG=str(d/"tested"),INSTALL_LOG=str(d/"installed"))
    env.update(kw)
    p=subprocess.run(["busybox","ash",str(d/"wrapper")],input=body,env=env,capture_output=True,timeout=15)
    self.assertEqual(p.returncode,0,p.stderr)
    self.assertFalse((d/"installed").exists())
    return json.loads(p.stdout.split(b"\r\n\r\n")[1])
   for mode in ("manual","verify_only"):
    (d/"policy").write_text(mode+"\n")
    out=call();self.assertEqual(out,{"verified":True,"install_allowed":False,"sha256":hashlib.sha256(data).hexdigest()})
    self.assertFalse((d/"receipt").exists())
   for query in ("apply","stable","stable-apply"):
    self.assertEqual(call(query=query)["error"],"installation_locked")
   self.assertEqual(call(ALLOW="false")["error"],"access_denied")
   (d/"reboot-pending").touch();self.assertEqual(call()["error"],"reboot_pending");(d/"reboot-pending").unlink()
   if real:
    changed=bytearray(data);changed[128]^=1
    self.assertEqual(call(bytes(changed))["error"],"signature_failed")
    self.assertTrue((d/"tested").exists())
    print("REAL_SIGNED_UPLOAD_CRYPTO=PASS; COMMIT="+SIGNED_CANDIDATES[digest]+"; SYSUPGRADE_T=MOCK_ONLY; INSTALL_TICKET=ABSENT",flush=True)
   else:
    print("FIXTURE_UPLOAD_BOUNDARY=PASS; REAL_CRYPTO=NOT_RUN",flush=True)
