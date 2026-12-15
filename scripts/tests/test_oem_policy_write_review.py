import copy,unittest
from pathlib import Path
from policy_write_review import *
from policy_read_review import historical as policy_read
from legacy_read_review import historical as legacy_read
from legacy_write_review import verified as legacy_write
ROOT=Path(__file__).resolve().parents[2]
class PolicyWriteReview(unittest.TestCase):
    def test_exact_transition_and_prior_reads(self):
        p=read(ROOT,PROOF);self.assertIsNotNone(historical(ROOT,p))
        rows=read(ROOT,"rebuild/oem-updated/operation-acceptance.json")["operations"]
        for op in OPS:self.assertTrue(review_valid(op,rows[op],REFERENCE,ROOT))
        self.assertFalse(review_valid("reset",rows["set_dmz"],REFERENCE,ROOT))
        self.assertIsNotNone(policy_read(ROOT));self.assertIsNotNone(legacy_read(ROOT));self.assertTrue(legacy_write(ROOT,p))
    def test_tampering_rejected(self):
        p=read(ROOT,PROOF)
        for n in (*ASSETS,"files/www/cgi-bin/webapi"):
            bad=copy.deepcopy(p);bad["files"][n]="0"*64
            self.assertIsNone(historical(ROOT,bad))
