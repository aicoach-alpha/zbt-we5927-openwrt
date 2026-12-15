"""Review binding regression; no live device or forged native evidence."""
import copy,unittest
from pathlib import Path
from unittest.mock import patch
from wifi_observation_review import *
ROOT=Path(__file__).resolve().parents[2]
class ObservationReview(unittest.TestCase):
    def test_native_exact_component_and_row(self):
        proof=read(ROOT,PROOF)
        row=read(ROOT,"rebuild/oem-updated/operation-acceptance.json")["operations"][OP]
        self.assertTrue(verified(ROOT,proof))
        self.assertTrue(review_valid(OP,row,REFERENCE,ROOT))
        self.assertFalse(review_valid("setWiFi2",row,REFERENCE,ROOT))
        self.assertFalse(review_valid(OP,dict(row,limitations="unverified"),REFERENCE,ROOT))
    def test_reject_drift_and_stale_receipt(self):
        proof=read(ROOT,PROOF)
        for name in (ASSET,"files/www/cgi-bin/webapi","development-manifest.json"):
            bad=copy.deepcopy(proof);bad["files"][name]="0"*64
            self.assertFalse(verified(ROOT,bad))
        with patch("wifi_observation_review.RECEIPT_SHA","0"*64):
            self.assertFalse(verified(ROOT,proof))
        self.assertFalse(verified(ROOT,read(ROOT,BASE+"baseline-exact-stage.json")))
