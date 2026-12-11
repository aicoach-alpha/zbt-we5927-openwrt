"""Negative cases for semantic-preserving source equivalence, fixture only."""
import json
import shutil
import unittest
from pathlib import Path
import test_oem_expanded_scoped_acceptance as fixture
from exact_stage_receipt import PROOF
from stager_equivalence import EQUIVALENCE,SCHEMA,sha,equivalent_hash
from stage_modules import STAGER,MODULES,partition,export
from scoped_stage_receipt import DISK,TUNNEL,STRICT_STAGER_SCOPES

class StagerEquivalence(unittest.TestCase):
    def setUp(self):
        self.f=fixture.ExpandedScopes();self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.root=self.f.root
        self.old=(self.root/STAGER).read_bytes()
        self.historic=(self.root/PROOF).read_text()
        self.legacy=json.loads((self.root/DISK.legacy).read_text())
        self.change()
    def change(self,kind="comment"):
        parts=partition(self.old)
        if kind=="comment":
            parts["disk"]=parts["disk"].replace(b"\n",b"\n        # equivalence fixture\n",1)
        elif kind=="behavior":
            parts["disk"]=parts["disk"].replace(b"\n",b"\n        print('behavior changed')\n",1)
        elif kind=="shared":
            parts["shared-prefix"]=b"# shared change\n"+parts["shared-prefix"]
        data=b"".join(parts.values());(self.root/STAGER).write_bytes(data)
        directory=self.root/MODULES
        if directory.exists():shutil.rmtree(directory)
        export(data,directory)
        self.stage=json.loads(self.historic)
        self.stage["source_stage_sha256"]=sha(data)
        self.e={"schema":SCHEMA,"reference_sha256":self.f.ref,"before_source":self.old.decode(),
                "before_stage_text":self.historic,"after_source_sha256":sha(data),
                "after_stage":self.stage,"changed_modules":["shared-prefix" if kind=="shared" else "disk"],
                "hardware_uat":"not_run","browser_uat":"not_run","flash_allowed":False}
        self.write()
    def write(self):
        (self.root/PROOF).write_text(json.dumps(self.stage))
        (self.root/EQUIVALENCE).write_text(json.dumps(self.e))
    def valid(self):
        return equivalent_hash(self.root,self.legacy,self.f.ref,self.stage)
    def test_equivalent_only_keeps_migrated_non_sensitive_scopes(self):
        self.assertTrue(self.valid())
        r=self.f.result()
        blocked={op for s,_ in self.f.reviews if s.name in STRICT_STAGER_SCOPES for op in s.operations}
        self.assertEqual({op for op,ok in r.items() if not ok},blocked)
        self.assertTrue(all(r[op] for op in DISK.operations+TUNNEL.operations))
    def test_semantic_edit_rejected(self):
        self.change("behavior");self.assertIsNone(self.valid())
    def test_shared_edit_rejected_even_if_ast_identical(self):
        self.change("shared");self.assertIsNone(self.valid())
    def test_actual_output_change_rejected(self):
        self.stage["files"]["files/www/oem-tools/index.html"]="0"*64
        self.write();self.assertIsNone(self.valid())
    def test_historical_source_or_stage_tampering_rejected(self):
        self.e["before_source"]+="\n";self.write();self.assertIsNone(self.valid())
        self.change();self.e["before_stage_text"]+="\n";self.write();self.assertIsNone(self.valid())
    def test_stale_missing_or_release_claim_rejected(self):
        self.e["flash_allowed"]=True;self.write();self.assertIsNone(self.valid())
        self.change();(self.root/EQUIVALENCE).unlink();self.assertIsNone(self.valid())
    def test_module_divergence_rejected(self):
        p=self.root/MODULES/"disk.part";p.write_bytes(p.read_bytes()+b"\n")
        self.assertIsNone(self.valid())
