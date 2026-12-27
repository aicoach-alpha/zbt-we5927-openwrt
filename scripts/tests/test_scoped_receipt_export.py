"""Regression for scoped source receipt export; no router access."""
import hashlib
import json
import runpy
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

class ScopedReceiptExport(unittest.TestCase):
    def setUp(self):
        self.ns = runpy.run_path(str(ROOT / "scripts/ci/renew-source-acceptance.py"))
        self.export = self.ns["export_receipts"]
        self.hashes = self.ns["scope_hashes"]

    def test_partial_cannot_masquerade_as_full(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            self.export(p, {"one": {"status": "pass"}}, ["one"], {"one", "two"})
            self.assertFalse((p / "owner-final-source-evidence.json").exists())
            r = json.loads((p / "scoped-source-evidence.json").read_text())
            self.assertIs(r["complete_ledger"], False)
            self.assertEqual(set(r["modules"]), {"one"})

    def test_full_and_incomplete_exports(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            with self.assertRaises(SystemExit):
                self.export(p, {"one": {}}, ["one", "two"], {"one", "two"})
            with self.assertRaises(SystemExit):
                self.export(p, {"one": {}}, ["one", "one"], {"one", "two"})
            self.assertEqual(list(p.iterdir()), [])
            self.export(p, {"one": {}, "two": {}}, ["one", "two"], {"one", "two"})
            self.assertEqual(set(json.loads((p / "owner-final-source-evidence.json").read_text())["modules"]), {"one", "two"})
            self.assertFalse((p / "scoped-source-evidence.json").exists())

    def test_exact_hash_and_symlink_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.hashes.__globals__["ROOT"] = root
            p = root / "source"
            p.write_bytes(b"before")
            r = {"implementation_files": ["source"], "test_source_files": []}
            before = self.hashes(r)
            self.assertEqual(before["source"], hashlib.sha256(b"before").hexdigest())
            p.write_bytes(b"after")
            self.assertNotEqual(self.hashes(r), before)
            (root / "alias").symlink_to(p)
            with self.assertRaises(SystemExit):
                self.hashes({"implementation_files": ["alias"], "test_source_files": []})
