import copy,unittest
from pathlib import Path
from unittest.mock import patch
from uplink_read_review import *
ROOT=Path(__file__).resolve().parents[2]
class UplinkReview(unittest.TestCase):
    def test_positive_and_write_exclusion(self):
        p=read(ROOT,PROOF)
        self.assertTrue(verified(ROOT,p))
        rows=read(ROOT,"rebuild/oem-updated/operation-acceptance.json")["operations"]
        for op in OPS:self.assertTrue(review_valid(op,rows[op],REFERENCE,ROOT))
        self.assertFalse(review_valid("set_wifi_apclient",rows["get_wifi_apclient_config"],REFERENCE,ROOT))
    def test_reject_modified_stage_and_receipt(self):
        p=read(ROOT,PROOF)
        for name in (ASSET,HOME,"files/www/cgi-bin/webapi"):
            b=copy.deepcopy(p);b["files"][name]="0"*64;self.assertFalse(verified(ROOT,b))
        with patch("uplink_read_review.RECEIPT_SHA","0"*64):self.assertFalse(verified(ROOT,p))
