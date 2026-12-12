"""Negative cases for scoped source acceptance, not firmware acceptance."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/"rebuild/oem-updated"))
from oem_receipt_fixture import baseline_root
from adapter_modules import ADAPTER, MODULES, WRITE_MODULES, assemble, digest
from exact_stage_receipt import BACKEND, PROOF
from scoped_stage_receipt import LEGACY, PILOT, OPS, STAGED_ADAPTER, TUNNEL, DISK, MESH, valid
from prebuild_gate import (tunnel_inventory_review_valid, disk_read_review_valid,
                           mesh_read_review_valid, check, check_candidate)

REVIEWS = ((TUNNEL,tunnel_inventory_review_valid),(DISK,disk_read_review_valid),(MESH,mesh_read_review_valid))
ALL_OPS = frozenset(op for spec,_ in REVIEWS for op in spec.operations)

class ScopedStage(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        base = baseline_root()
        self.receipt = json.loads((base/LEGACY).read_text())
        self.acceptance = json.loads((base/"rebuild/oem-updated/operation-acceptance.json").read_text())
        self.ref = self.acceptance["reference_sha256"]
        paths = set(BACKEND.values())
        for spec,_ in REVIEWS:
            review=json.loads((base/spec.legacy).read_text())
            paths.update(set(review["source_sha256"]) | set(review["logs"]) | {spec.legacy,spec.receipt})
        for name in paths:
            out = self.root/name
            out.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(base/name,out)
        shutil.copytree(base/MODULES,self.root/MODULES)
        shutil.copytree(base/WRITE_MODULES,self.root/WRITE_MODULES)
        self.assertTrue(self.verify())

    def verify(self):
        return all(verify(op,self.acceptance["operations"][op],self.ref,self.root)
                   for spec,verify in REVIEWS for op in spec.operations)

    def restage_adapter(self, module):
        target = self.root/MODULES/module
        data = target.read_bytes()
        target.write_bytes(data.replace(b"\n",b"\n        # scoped drift fixture\n",1))
        adapter = assemble(self.root/MODULES)
        (self.root/ADAPTER).write_bytes(adapter)
        path = self.root/PROOF
        proof = json.loads(path.read_text())
        proof["files"][STAGED_ADAPTER] = digest(adapter)
        path.write_text(json.dumps(proof))

    def test_unrelated_module_does_not_invalidate_tunnel(self):
        self.restage_adapter("get_openvpn_status.part")
        self.assertTrue(self.verify())

    def test_unknown_module_requires_review(self):
        self.restage_adapter("get_sys_version.part")
        from unittest.mock import patch
        from scoped_stage_receipt import TESTS
        with patch.dict(TESTS, {k:v for k,v in TESTS.items() if k != ("read","get_sys_version")}, clear=True):
            self.assertFalse(self.verify())

    def test_own_module_drift_invalidates(self):
        self.restage_adapter("get_ss_dns.part")
        self.assertFalse(self.verify())

    def test_shared_prefix_drift_invalidates(self):
        self.restage_adapter("shared-prefix.part")
        self.assertFalse(self.verify())

    def test_module_and_adapter_must_agree(self):
        p = self.root/MODULES/"get_n2n.part"
        p.write_bytes(p.read_bytes()+b"\n")
        self.assertFalse(self.verify())

    def test_stale_exact_stage_rejected(self):
        prior = (self.root/PROOF).read_bytes()
        self.restage_adapter("get_openvpn_status.part")
        (self.root/PROOF).write_bytes(prior)
        self.assertFalse(self.verify())

    def test_nonadapter_stage_drift_rejected(self):
        path = self.root/PROOF
        proof = json.loads(path.read_text())
        proof["files"]["files/www/oem-tools/index.html"] = "0"*64
        path.write_text(json.dumps(proof))
        self.assertFalse(self.verify())

    def test_log_tampering_rejected(self):
        path = self.root/next(iter(self.receipt["logs"]))
        path.write_bytes(path.read_bytes()+b"\n# drift\n")
        self.assertFalse(self.verify())

    def test_invalid_scoped_receipt_cannot_fall_back(self):
        (self.root/PILOT).write_text("{}")
        self.assertFalse(self.verify())

    def test_wrong_reference_rejected(self):
        self.assertFalse(valid(self.root,self.receipt,"0"*64))

    def test_release_gate_unchanged(self):
        manifest = {"reference_sha256":self.ref,"operations":dict.fromkeys(self.acceptance["operations"])}
        candidate = check_candidate(manifest,self.acceptance,root=baseline_root())
        self.assertEqual(len(candidate[1]),39)
        self.assertTrue(ALL_OPS.isdisjoint(candidate[1]))
        self.assertTrue(ALL_OPS.issubset(check(manifest,self.acceptance)[1]))

if __name__=="__main__":
    unittest.main()
