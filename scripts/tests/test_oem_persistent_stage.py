"""Cache guard unit tests; no real vendor or release acceptance implied."""
import json
import tempfile
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"rebuild/oem-updated"))
import persistent_stage as stage

class PersistentStage(unittest.TestCase):
    def test_different_source_and_proof_have_different_keys(self):
        original={"inputs":{"stage.py":{"sha256":"a","mode":420}},"proof":{"files":{"x":"b"}}}
        self.assertNotEqual(stage.canonical(original),stage.canonical(dict(original,inputs={"stage.py":{"sha256":"z","mode":420}})))
        self.assertNotEqual(stage.canonical(original),stage.canonical(dict(original,proof={"files":{"x":"z"}})))
    def test_reuse_checks_bytes_and_modes(self):
        with tempfile.TemporaryDirectory() as tmp:
            e=Path(tmp);pkg=e/"package";pkg.mkdir();p=pkg/"x";p.write_bytes(b"fixture")
            expected={"proof":{"files":{"x":"test"}},"inputs":{}}
            (e/"cache.json").write_text(json.dumps({"identity":expected,"package_modes":stage.file_modes(pkg)}))
            with patch.object(stage,"capture",return_value=expected["proof"]) as capture:
                self.assertFalse(stage.verify(e,expected,e,e/"vendor")["stage_executed"])
                capture.assert_called_once()
            with patch.object(stage,"capture",return_value={"files":{"x":"changed"}}):
                with self.assertRaises(ValueError):stage.verify(e,expected,e,e/"vendor")
            p.chmod(0o700)
            with self.assertRaises(ValueError):stage.verify(e,expected,e,e/"vendor")
    def test_volatile_cache_rejected_and_wrong_vendor_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);v=root/"bad.bin";v.write_bytes(b"bad")
            with self.assertRaises(ValueError):stage.identity(root,v)
            with self.assertRaises(ValueError):stage.secure_directory(root/"cache",root/"source")
    def test_existing_cache_mismatch_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=Path(tmp);expected={"proof":{},"inputs":{}}
            cache=r/"cache";cache.mkdir(mode=0o700)
            e=cache/stage.canonical(expected);e.mkdir();(e/"cache.json").write_text("{}")
            with patch.object(stage,"secure_directory",return_value=cache),patch.object(stage,"identity",return_value=expected),patch.object(stage,"bounded_test") as run:
                with self.assertRaises(KeyError):stage.ensure(r,r/"vendor",cache)
                run.assert_not_called()
                self.assertEqual((e/"cache.json").read_text(),"{}")
