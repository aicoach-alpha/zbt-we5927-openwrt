"""Offline regression of exact unsigned-build binding; real crypto replay separate."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import verify_veci_signed_binding as b

class Binding(unittest.TestCase):
    def test_signature_alone_does_not_bind_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp); u=d/"u"; s=d/"s"; k=d/"key"
            u.write_bytes(b"original");s.write_bytes(b"original+certificate")
            k.write_bytes(b"public")
            h=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
            args=(u,h(u),s,h(s),k)
            with patch.object(b,"KEY_SHA",h(k)), patch.object(b,"verify",return_value={"signature_against_existing_keys":"PASS"}), patch.object(b.subprocess,"run",return_value=subprocess.CompletedProcess([],0,b"original",b"")):
                result=b.bind_signed(*args)
                self.assertTrue(result["unsigned_payload_byte_identical"])
                self.assertFalse(result["flash_allowed"])
            with patch.object(b,"KEY_SHA",h(k)), patch.object(b,"verify",return_value={"signature_against_existing_keys":"PASS"}), patch.object(b.subprocess,"run",return_value=subprocess.CompletedProcess([],0,b"another build",b"")):
                with self.assertRaisesRegex(b.GateError,"not the requested"):
                    b.bind_signed(*args)
    def test_wrong_key_digest_rejected_before_crypto(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp);u=d/"u";s=d/"s";k=d/"key"
            u.write_bytes(b"original");s.write_bytes(b"original+cert");k.write_bytes(b"wrong")
            h=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
            with patch.object(b,"verify") as verify:
                with self.assertRaisesRegex(b.GateError,"SHA-256"):
                    b.bind_signed(u,h(u),s,h(s),k)
                verify.assert_not_called()
    def test_symlink_and_oversize_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp);p=d/"data";p.write_bytes(b"12345")
            link=d/"link";link.symlink_to(p)
            with self.assertRaises(OSError):
                b.snapshot(link,10,hashlib.sha256(b"12345").hexdigest())
            with self.assertRaises(b.GateError):
                b.snapshot(p,4,hashlib.sha256(b"12345").hexdigest())

    def test_signed_trailer_cannot_consume_reserved_headroom(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp);u=d/"u";s=d/"s";k=d/"key"
            u.write_bytes(b"original");s.write_bytes(b"original+certificate")
            k.write_bytes(b"public")
            h=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
            with patch.object(b,"FULL_IMAGE_LIMIT",len(u.read_bytes())), patch.object(b,"KEY_SHA",h(k)), patch.object(b,"verify") as verify:
                with self.assertRaises(b.GateError):
                    b.bind_signed(u,h(u),s,h(s),k)
                verify.assert_not_called()

    def test_exact_headroom_boundary_is_not_flash_approval(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp);u=d/"u";s=d/"s";k=d/"key"
            u.write_bytes(b"original");s.write_bytes(b"original+certificate")
            k.write_bytes(b"public")
            h=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
            with patch.object(b,"FULL_IMAGE_LIMIT",s.stat().st_size), patch.object(b,"KEY_SHA",h(k)), patch.object(b,"verify",return_value={"signature_against_existing_keys":"PASS"}), patch.object(b.subprocess,"run",return_value=subprocess.CompletedProcess([],0,b"original",b"")):
                result=b.bind_signed(u,h(u),s,h(s),k)
            self.assertFalse(result["flash_allowed"])
            self.assertEqual(result["remaining_partition_bytes"],b.MTD_MAX-s.stat().st_size)
            self.assertEqual(b.FULL_IMAGE_LIMIT,b.MTD_MAX-1048576)
