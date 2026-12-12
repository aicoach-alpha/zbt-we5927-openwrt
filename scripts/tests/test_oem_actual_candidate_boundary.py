"""Test the real checkout separately from historical regression fixtures."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"rebuild/oem-updated"))
from prebuild_gate import check,check_candidate
from oem_receipt_fixture import baseline_root
from exact_stage_receipt import PROOF

class CandidateBoundary(unittest.TestCase):
    def test_historical_and_actual_are_distinct(self):
        base=baseline_root()
        a=json.loads((base/"rebuild/oem-updated/operation-acceptance.json").read_text())
        m={"reference_sha256":a["reference_sha256"],"operations":a["operations"]}
        self.assertEqual(len(check_candidate(m,a,root=base)[1]),39)
        actual=json.loads((ROOT/"rebuild/oem-updated/operation-acceptance.json").read_text())
        current={"reference_sha256":actual["reference_sha256"],"operations":actual["operations"]}
        explicit=check_candidate(current,actual,root=ROOT)
        self.assertEqual(explicit,check_candidate(current,actual))
        _,blocked,gates=explicit
        _,release,release_gates=check(current,actual)
        self.assertTrue(set(blocked).issubset(release))
        self.assertTrue(all(op in blocked for op,row in actual["operations"].items()
                            if row["state"]=="UNIMPLEMENTED"))
        self.assertTrue(all(g in release_gates for g,value in actual["additional_gates"].items()
                            if not value))
        # A historical baseline must never be selected by the actual gate.
        # Copy a real source tree then remove the exact current stage proof.
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            for folder in ("rebuild","source","scripts","docs",".github"):
                shutil.copytree(base/folder,path/folder)
            (path/PROOF).unlink()
            _,missing,_=check_candidate(m,a,root=path)
            self.assertIn("get_disk",missing)
            self.assertIn("get_mesh_topology",missing)
        print("ACTUAL_CANDIDATE_BLOCKED="+str(len(blocked))+
              "; RELEASE_BLOCKED="+str(len(release))+"; CANDIDATE_GATES="+str(len(gates)))
