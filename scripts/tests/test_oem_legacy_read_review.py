import copy,unittest
from pathlib import Path
from legacy_read_review import *
from wifi_observation_review import verified as wifi
from wifi_regulatory_review import retained
from uplink_read_review import verified as uplink
from openvpn_observation_review import prior_proof
ROOT=Path(__file__).resolve().parents[2]
class LegacyReadReview(unittest.TestCase):
    def test_current_and_retained_components(self):
        p=read(ROOT,PROOF)
        self.assertIsNotNone(prior(ROOT,p))
        rows=read(ROOT,"rebuild/oem-updated/operation-acceptance.json")["operations"]
        for op in OPS:self.assertTrue(review_valid(op,rows[op],REFERENCE,ROOT))
        self.assertFalse(review_valid("set_pptp",rows["get_pptp_msg"],REFERENCE,ROOT))
        self.assertIsNotNone(prior_proof(ROOT,p))
        self.assertTrue(wifi(ROOT,p));self.assertTrue(retained(ROOT,p));self.assertTrue(uplink(ROOT,p))
    def test_stage_tampering_rejected(self):
        p=read(ROOT,PROOF)
        for name in (*ASSETS,"files/www/cgi-bin/webapi","files/www/assets/js/home.5db31f8c.js"):
            bad=copy.deepcopy(p);bad["files"][name]="0"*64
            self.assertIsNone(prior(ROOT,bad))
