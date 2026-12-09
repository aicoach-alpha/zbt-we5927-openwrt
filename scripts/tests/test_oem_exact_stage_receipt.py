"""Exact current package proof must reject changed/missing/extra bytes."""
import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("oem_exact_stage", ROOT/"rebuild/oem-updated/exact_stage_receipt.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

class ExactStageReceipt(unittest.TestCase):
    def test_inventory_rejects_drift(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            (p/"development-manifest.json").write_text("{}")
            (p/"asset.js").write_text("original")
            proof = {"files": mod.inventory(p)}
            self.assertTrue(mod.matches_package(p, proof))
            (p/"asset.js").write_text("changed")
            self.assertFalse(mod.matches_package(p, proof))
            (p/"asset.js").write_text("original")
            (p/"extra").touch()
            self.assertFalse(mod.matches_package(p, proof))
            (p/"extra").unlink()
            (p/"asset.js").unlink()
            self.assertFalse(mod.matches_package(p, proof))
            (p/"asset.js").symlink_to(p/"development-manifest.json")
            self.assertFalse(mod.matches_package(p, proof))

    def test_exact_proof_policy(self):
        proof = json.loads((ROOT/mod.PROOF).read_text())
        src = hashlib.sha256((ROOT/"rebuild/oem-updated/stage_variant.py").read_bytes()).hexdigest()
        paths = ["files/www/cgi-bin/webapi", "files/www/assets/js/app.d4300432.js"]
        self.assertTrue(mod.valid(proof, src, mod.REFERENCE, paths))
        self.assertFalse(mod.valid(proof, "0"*64, mod.REFERENCE, paths))
        self.assertFalse(mod.valid(proof, src, "0"*64, paths))
        self.assertFalse(mod.valid(proof, src, mod.REFERENCE, ["absent"]))
        self.assertFalse(mod.valid(proof|{"flash_allowed":True}, src, mod.REFERENCE, paths))
        self.assertFalse(mod.valid(proof|{"hardware_uat":"pass"}, src, mod.REFERENCE, paths))
