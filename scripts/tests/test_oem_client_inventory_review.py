"""Test the new candidate-only receipt validator, including tampering."""
import copy,json,tempfile,unittest
from pathlib import Path
from client_inventory_review import *
ROOT=Path(__file__).resolve().parents[2]
class ClientInventoryReview(unittest.TestCase):
    def test_exact_read_only_scope_and_failure_on_invalid_receipt(self):
        registry=json.loads((ROOT/"rebuild/oem-updated/operation-acceptance.json").read_text())["operations"]
        # Historical checkout may precede this explicit source review.
        for op in OPS:
            self.assertTrue(review_valid(op,registry[op],REFERENCE,ROOT))
            for patch in ({"state":"FUNCTIONAL_PASS"},{"evidence":"unverified"},{"source_review":"unverified"},{"limitations":"pending"}):
                self.assertFalse(review_valid(op,registry[op]|patch,REFERENCE,ROOT))
            self.assertFalse(review_valid(op,registry[op],"invalid",ROOT))
            self.assertFalse(review_valid("set_wifi_client",registry[op],REFERENCE,ROOT))
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            # Incomplete and modified evidence must not be accepted.
            p=root/RECEIPT;p.parent.mkdir(parents=True);p.write_bytes((ROOT/RECEIPT).read_bytes())
            self.assertFalse(review_valid("get_arp",registry["get_arp"],REFERENCE,root))
            data=json.loads(p.read_text());data["flash_allowed"]=True;p.write_text(json.dumps(data))
            self.assertFalse(review_valid("get_arp",registry["get_arp"],REFERENCE,root))
