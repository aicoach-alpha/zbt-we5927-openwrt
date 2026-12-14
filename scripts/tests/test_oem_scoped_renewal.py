"""Offline unit tests for renewal checkpoint boundaries."""
import sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"rebuild/oem-updated"))
import scoped_renewal as r

class ScopedRenewal(unittest.TestCase):
    def test_native_unknown_and_known_lanes(self):
        self.assertEqual(r.lane(["test_oem_tunnel_inventory_scope.NativeInventory.test_public_profile_inventory_serialization"]),"native")
        self.assertEqual(r.lane(["test_oem_mesh_exact_scope.MeshScope.test_stage_and_gateway"]),"offline")
        self.assertEqual(r.lane(["test_unknown.Class.test_method"]),"native")
    def test_only_exact_successful_raw_log_reused(self):
        ids=["test_x.X.test_x"];identity={"candidate":"a"}
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"passed.txt"
            p.write_text("test_x (test_x.X.test_x) ... ok\n\nRan 1 test in 0.01s\n\nOK\n")
            row={"identity":identity,"ids":ids,"exit_code":0,"log_sha256":r.sha(p)}
            self.assertTrue(r.passed(p,row,identity,ids))
            self.assertFalse(r.passed(p,row,{"candidate":"b"},ids))
            self.assertFalse(r.passed(p,dict(row,exit_code=1),identity,ids))
            p.write_text("test_x (test_x.X.test_x) ... skipped\n")
            self.assertFalse(r.passed(p,dict(row,log_sha256=r.sha(p)),identity,ids))
    def test_volatile_checkpoint_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):r.cache_dir(Path(tmp)/"cache",Path(tmp)/"root")
