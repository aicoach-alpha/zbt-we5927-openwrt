import json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
BASE=Path(__file__).resolve().parents[2]/"rebuild/oem-updated"
sys.path.insert(0,str(BASE))
from progress import report,QUEUES
from prebuild_gate import check_candidate
class ProgressQueues(unittest.TestCase):
    def test_exact_disjoint_work_queues(self):
        a=json.loads((BASE/"operation-acceptance.json").read_text())
        m={"reference_sha256":a["reference_sha256"],"operations":a["operations"]}
        _,blocked,gates=check_candidate(m,a)
        r=report()
        q=r["candidate_work_queues"]
        flat=[op for row in q.values() for op in row["operations"]]
        self.assertEqual(set(q),set(QUEUES))
        self.assertEqual(sorted(flat),sorted(blocked))
        self.assertEqual(len(flat),len(set(flat)))
        for row in q.values():self.assertEqual(row["count"],len(row["operations"]))
        self.assertEqual(r["candidate_accepted_operations"],len(a["operations"])-len(blocked))
        self.assertEqual(r["candidate_source_gate_ready"],not blocked and not gates)
        self.assertTrue(all(a["operations"][op]["state"]=="UNIMPLEMENTED" for op in q["unimplemented"]["operations"]))
    def test_zero_queues_and_gate_distinction(self):
        import collections
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            p=root/"rebuild/oem-updated/operation-acceptance.json"
            p.parent.mkdir(parents=True)
            p.write_text(json.dumps({"reference_sha256":"a"*64,"operations":{"a":{"state":"SOURCE_COMPLETE"}}}))
            counts=collections.Counter({"SOURCE_COMPLETE":1})
            with patch("progress.check",return_value=(counts,["a"],["physical_uat"])),patch("progress.check_candidate",return_value=(counts,[],["review"])):
                r=report(root)
                self.assertEqual(r["candidate_accepted_operations"],1)
                self.assertFalse(r["candidate_source_gate_ready"])
                self.assertFalse(r["release_gate_ready"])
                self.assertEqual(r["release_accepted_operations"],0)
                self.assertEqual(set(r["candidate_work_queues"]),set(QUEUES))
                self.assertTrue(all(v=={"count":0,"operations":[]} for v in r["candidate_work_queues"].values()))
