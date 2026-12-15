import copy,unittest
from pathlib import Path
from openvpn_observation_review import *
from uplink_read_review import verified as uplink
from wifi_observation_review import verified as wifi
from wifi_regulatory_review import retained
ROOT=Path(__file__).resolve().parents[2]
class OpenVPNReview(unittest.TestCase):
    def test_exact_transition_preserves_unmodified_components(self):
        p=read(ROOT,PROOF)
        self.assertIsNotNone(prior_proof(ROOT,p))
        row=read(ROOT,"rebuild/oem-updated/operation-acceptance.json")["operations"][OP]
        self.assertTrue(review_valid(OP,row,REFERENCE,ROOT))
        self.assertFalse(review_valid("set_openvpn",row,REFERENCE,ROOT))
        self.assertTrue(uplink(ROOT,p));self.assertTrue(wifi(ROOT,p));self.assertTrue(retained(ROOT,p))
    def test_reject_modified_proof(self):
        p=read(ROOT,PROOF)
        for name in (*ASSETS,"files/www/cgi-bin/webapi","files/www/assets/js/home.5db31f8c.js"):
            b=copy.deepcopy(p);b["files"][name]="0"*64
            self.assertIsNone(prior_proof(ROOT,b))
