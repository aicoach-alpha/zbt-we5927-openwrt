"""Negative-path release validation: no mocked signature is ever reported as real."""
import hashlib
import importlib.util
import pathlib
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "verify_veci_image.py"
spec = importlib.util.spec_from_file_location("veci_image_gate", SCRIPT)
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


class FailClosedImageTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = pathlib.Path(self.directory.name)
        self.image = self.root / "candidate.bin"
        self.image.write_bytes(b"not a firmware image")
        self.sha = hashlib.sha256(self.image.read_bytes()).hexdigest()
        self.trust = self.root / "trusted-keys"
        self.trust.mkdir()

    def test_wrong_hash_refused(self):
        with self.assertRaisesRegex(gate.GateError, "SHA-256 mismatch"):
            gate.check_image_file(self.image, "0" * 64)

    def test_bad_hash_encoding_refused(self):
        with self.assertRaisesRegex(gate.GateError, "expected SHA-256"):
            gate.check_image_file(self.image, "not-a-hash")

    def test_missing_image_refused(self):
        with self.assertRaisesRegex(gate.GateError, "unavailable"):
            gate.check_image_file(self.root / "missing.bin", self.sha)

    def test_symlink_refused(self):
        alias = self.root / "alias.bin"
        alias.symlink_to(self.image)
        with self.assertRaisesRegex(gate.GateError, "symlink"):
            gate.check_image_file(alias, self.sha)

    def test_size_limit_refused(self):
        image = self.root / "too-big.bin"
        with image.open("wb") as stream:
            stream.truncate(gate.MTD_MAX + 1)
        with self.assertRaisesRegex(gate.GateError, "overflow"):
            gate.check_image_file(image, "0" * 64)

    def test_wrong_board_refused(self):
        with self.assertRaisesRegex(gate.GateError, "board"):
            gate.check_metadata({
                "supported_devices": ["unrelated,board"],
                "version": {"target": gate.TARGET, "version": gate.VERSION},
            })

    def test_wrong_release_refused(self):
        with self.assertRaisesRegex(gate.GateError, "release"):
            gate.check_metadata({
                "supported_devices": [gate.BOARD],
                "version": {"target": gate.TARGET, "version": "25.12.5"},
            })

    def test_missing_trust_anchor_refused(self):
        with self.assertRaisesRegex(gate.GateError, "contains no keys"):
            gate.verify(self.image, self.sha, self.trust)

    def test_missing_verifier_refused_even_with_key_file(self):
        (self.trust / "existing-router-key.pub").write_text("dummy")
        with self.assertRaisesRegex(gate.GateError, "missing verification tool"):
            gate.verify(self.image, self.sha, self.trust,
                        fwtool="/definitely/missing/fwtool")

    def test_signature_missing_refused(self):
        (self.trust / "existing-router-key.pub").write_text("dummy")
        dummy = self.root / "stub-fwtool"
        dummy.write_text("""#!/bin/sh
if [ "$1" = "-i" ]; then
  echo '{"supported_devices":["zbtlink,zbt-we5927"],"version":{"target":"ramips/mt76x8","version":"25.12.6"}}' > "$2"
  exit 0
fi
# Certificate intentionally absent; fail closed.
exit 1
""")
        dummy.chmod(0o755)
        with self.assertRaisesRegex(gate.GateError, "missing firmware ucert"):
            gate.verify(self.image, self.sha, self.trust, fwtool=str(dummy))


    def fake_tools(self):
        # Real subprocess lifecycle with synthetic tool behavior. This is not
        # real signature evidence and never produces a release receipt.
        import sys
        (self.trust / "existing-router-key.pub").write_text("fixture")
        fw = self.root / "fwtool"
        fw.write_text("#!"+sys.executable+"\n"+"""import sys, pathlib, os, time
a=sys.argv[1:]
if a[0]=='-i':
 pathlib.Path(a[1]).write_text('{"supported_devices":["zbtlink,zbt-we5927"],"version":{"target":"ramips/mt76x8","version":"25.12.6"}}')
elif a[0]=='-s':pathlib.Path(a[1]).write_bytes(b"fixture cert")
elif a[0]=='-T':
 pathlib.Path(os.environ["EXTRACT_PID"]).write_text(str(os.getpid()))
 if os.environ.get("EXTRACT_MODE")=="timeout":time.sleep(30)
 if os.environ.get("EXTRACT_MODE")=="oversize":sys.stdout.buffer.write(b"x"*100)
 else:sys.stdout.buffer.write(b"payload")
else:sys.exit(9)
""")
        uc = self.root / "ucert"
        uc.write_text("#!"+sys.executable+"\n"+"""import sys, pathlib, os, time
a=sys.argv[1:];assert a[0]=='-V' and a[1]=='-m' and a[2]!='-'
assert pathlib.Path(a[2]).read_bytes()==b"payload"
pathlib.Path(os.environ["VERIFY_PID"]).write_text(str(os.getpid()))
if os.environ.get("VERIFY_MODE")=="timeout":time.sleep(30)
sys.exit(1) # deliberately invalid signature
""")
        for p in (fw,uc):p.chmod(0o700)
        return fw,uc

    def test_early_signature_failure_reaps_extractor_and_verifier(self):
        import os
        from unittest.mock import patch
        fw,uc=self.fake_tools()
        ep=self.root/"extract-pid";vp=self.root/"verify-pid"
        with patch.dict(os.environ,EXTRACT_PID=str(ep),VERIFY_PID=str(vp)):
            with self.assertRaisesRegex(gate.GateError,"signature failed"):
                gate.verify(self.image,self.sha,self.trust,str(fw),str(uc))
        for p in (ep,vp):
            with self.assertRaises(ProcessLookupError):os.kill(int(p.read_text()),0)

    def test_invalid_extracted_payload_never_reaches_verifier(self):
        import os
        from unittest.mock import patch
        fw,uc=self.fake_tools();ep=self.root/"extract-pid";vp=self.root/"verify-pid"
        with patch.dict(os.environ,EXTRACT_PID=str(ep),VERIFY_PID=str(vp),EXTRACT_MODE="oversize"):
            with self.assertRaisesRegex(gate.GateError,"invalid extracted"):
                gate.verify(self.image,self.sha,self.trust,str(fw),str(uc))
        self.assertFalse(vp.exists())

    def test_extraction_and_verification_timeouts_reap_owned_children(self):
        import os,subprocess,time
        from unittest.mock import patch
        fw,uc=self.fake_tools();ep=self.root/"extract-pid";vp=self.root/"verify-pid"
        original=subprocess.run
        def short_timeout(args,**kw):
            if args[1] in ("-T","-V"):kw["timeout"]=0.3
            return original(args,**kw)
        for which in ("EXTRACT","VERIFY"):
            for p in (ep,vp):p.unlink(missing_ok=True)
            env=dict(EXTRACT_PID=str(ep),VERIFY_PID=str(vp),EXTRACT_MODE="",VERIFY_MODE="")
            env[which+"_MODE"]="timeout"
            start=time.monotonic()
            with patch.dict(os.environ,env),patch.object(gate.subprocess,"run",side_effect=short_timeout):
                with self.assertRaisesRegex(gate.GateError,"verifier failed"):
                    gate.verify(self.image,self.sha,self.trust,str(fw),str(uc))
            self.assertLess(time.monotonic()-start,5)
            self.assertTrue((ep if which=="EXTRACT" else vp).exists())
            for p in (ep,vp):
                if p.exists():
                    with self.assertRaises(ProcessLookupError):os.kill(int(p.read_text()),0)


if __name__ == "__main__":
    unittest.main()
