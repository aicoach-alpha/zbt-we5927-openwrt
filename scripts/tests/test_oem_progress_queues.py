import json,subprocess,sys,unittest
from pathlib import Path
BASE=Path(__file__).resolve().parents[2]/"rebuild/oem-updated"
sys.path.insert(0,str(BASE))
from prebuild_gate import check_candidate
class ProgressQueues(unittest.TestCase):
 def test_exact_disjoint_work_queues(self):
  a=json.loads((BASE/"operation-acceptance.json").read_text())
  _,blocked,_=check_candidate({"reference_sha256":a["reference_sha256"],"operations":a["operations"]},a)
  r=json.loads(subprocess.check_output([sys.executable,str(BASE/"progress.py")],text=True,timeout=120))
  q=r["candidate_work_queues"]
  flat=[op for row in q.values() for op in row["operations"]]
  self.assertEqual(sorted(flat),sorted(blocked))
  self.assertEqual(len(flat),len(set(flat)))
  for row in q.values():self.assertEqual(row["count"],len(row["operations"]))
  self.assertTrue(all(a["operations"][op]["state"]=="UNIMPLEMENTED" for op in q["unimplemented"]["operations"]))
