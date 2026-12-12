"""Cross-operation dependencies and fail-closed source acceptance migration."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import test_oem_scoped_stage_receipt as fixture
ROOT=fixture.ROOT
from oem_receipt_fixture import baseline_root
from scoped_stage_receipt import SCOPES, TUNNEL, DISK, FIREWALL_DEFAULTS, IMEI, POWER, WATCHDOG
from adapter_modules import MODULES, WRITE_MODULES
from exact_stage_receipt import BACKEND, PROOF
from adapter_development import TESTS
import prebuild_gate as gate

class ExpandedScopes(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        base=baseline_root()
        self.acceptance=json.loads((base/"rebuild/oem-updated/operation-acceptance.json").read_text())
        self.ref=self.acceptance["reference_sha256"]
        self.reviews=[(s,getattr(gate,("diagnostic" if s.name=="diagnostics" else s.name.replace("-","_"))+"_review_valid")) for s in SCOPES]
        paths=set(BACKEND.values()) | {PROOF}
        for s,_ in self.reviews:
            legacy=json.loads((base/s.legacy).read_text())
            paths.update(set(legacy["source_sha256"])|set(legacy["logs"])|{s.legacy,s.receipt})
        for name in paths:
            target=self.root/name
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(base/name,target)
        shutil.copytree(base/MODULES,self.root/MODULES)
        shutil.copytree(base/WRITE_MODULES,self.root/WRITE_MODULES)

    def result(self):
        return {op:verify(op,self.acceptance["operations"][op],self.ref,self.root)
                for scope,verify in self.reviews for op in scope.operations}

    def restage(self, module):
        fixture.ScopedStage.restage_adapter(self,module)

    def test_all_reviewed_scopes_retain_baseline_acceptance(self):
        self.assertEqual(len(SCOPES),33)
        r=self.result()
        self.assertEqual(len(r),84)
        self.assertTrue(all(r.values()))

    def test_forward_change_only_invalidates_cross_fixture_scope(self):
        self.restage("get_redirect_dnat.part")
        blocked={op for op,ok in self.result().items() if not ok}
        self.assertEqual(blocked,set(FIREWALL_DEFAULTS.operations))

    def test_radio_dependency_not_ignored(self):
        self.restage("get_4g.part")
        r=self.result()
        self.assertTrue(all(not r[op] for s in (IMEI,POWER,WATCHDOG) for op in s.operations))
        self.assertTrue(all(r[op] for op in TUNNEL.operations))

    def test_disk_cross_test_dependency_not_ignored(self):
        self.restage("get_system_status.part")
        r=self.result()
        self.assertFalse(r[DISK.operations[0]])

    def test_registered_group_inventory(self):
        from adapter_modules import partition, ADAPTER, WRITE_ADAPTER
        groups={v:set(partition((ROOT/p).read_bytes(),v)[1]) for v,p in (("read",ADAPTER),("write",WRITE_ADAPTER))}
        self.assertTrue(all(name in groups[v] for v,name in TESTS))
        self.assertEqual(set(TESTS), {(v,n) for v,names in groups.items() for n in names})
        for ids in TESTS.values():
            for test_id in ids:
                self.assertTrue((ROOT/"scripts/tests"/(test_id.split(".")[0]+".py")).is_file())
