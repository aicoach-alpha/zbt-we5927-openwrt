import copy,unittest
from pathlib import Path
from legacy_write_review import *
ROOT=Path(__file__).resolve().parents[2]
class LegacyWriteReview(unittest.TestCase):
    def test_exact_policy_predecessor_and_narrow_scope(self):
        p=read(ROOT,PROOF);self.assertTrue(verified(ROOT,p))
        rows=read(ROOT,"rebuild/oem-updated/operation-acceptance.json")["operations"]
        for op in OPS:self.assertTrue(review_valid(op,rows[op],REFERENCE,ROOT))
        self.assertFalse(review_valid("set_acl_rule",rows["set_pptp"],REFERENCE,ROOT))
    def test_stage_tampering_fails(self):
        p=read(ROOT,PROOF)
        for name in ("files/www/oem-tools/tools.js","files/www/cgi-bin/webapi","files/usr/libexec/oem-updated/write-adapter"):
            q=copy.deepcopy(p);q["files"][name]="0"*64;self.assertFalse(verified(ROOT,q))
