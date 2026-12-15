import copy,unittest
from pathlib import Path
from wifi_write_review import *
ROOT=Path(__file__).resolve().parents[2]
class WifiWriteReview(unittest.TestCase):
    def test_exact_native_scope(self):
        p=read(ROOT,PROOF);self.assertTrue(verified(ROOT,p))
        rows=read(ROOT,"rebuild/oem-updated/operation-acceptance.json")["operations"]
        for op in OPS:self.assertTrue(review_valid(op,rows[op],REFERENCE,ROOT))
        self.assertFalse(review_valid("set_wifi_power",rows["setWiFi2"],REFERENCE,ROOT))
    def test_tampered_stage(self):
        p=read(ROOT,PROOF);p["files"]["files/www/cgi-bin/webapi"]="0"*64
        self.assertFalse(verified(ROOT,p))
