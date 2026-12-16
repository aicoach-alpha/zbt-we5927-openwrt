"""Exact unchanged HTTPS app and additive, distinct maintenance-only ACL."""
import os,json,hashlib,unittest
from pathlib import Path
from exact_stage_receipt import PROOF,matches_package
from password_stage_transition import APP,ACL,OLD,NEW,DIR
from stage_variant import REPLACEMENTS
ROOT=Path(__file__).resolve().parents[2]
@unittest.skipUnless(os.getenv("VECI_TEST_OEM_STAGED"),"exact staged package required")
class PasswordIntegratedStage(unittest.TestCase):
    def test_exact_app_and_additive_reset_acl(self):
        pkg=Path(os.environ["VECI_TEST_OEM_STAGED"]);proof=json.loads((ROOT/PROOF).read_text())
        self.assertTrue(matches_package(pkg,proof))
        delta=json.loads((ROOT/DIR/"stage-delta.json").read_text())
        sha=lambda b:hashlib.sha256(b).hexdigest()
        app=(pkg/APP).read_bytes();self.assertEqual(sha(app),NEW)
        for anchor in ('console.log("时区"', 'e.footer_value.splice(5,1,'):
            pair=[(x,y) for x,y in REPLACEMENTS if anchor in x];self.assertEqual(len(pair),1)
            old,new=pair[0];self.assertEqual(app.count(new.encode()),1);app=app.replace(new.encode(),old.encode())
        self.assertEqual(sha(app),OLD);self.assertEqual(OLD,delta["changed"][APP]["after"])
        acl=json.loads((pkg/ACL).read_text())
        self.assertEqual(acl.pop("oem-maintenance-admin"),{"description":"Release-approved explicit factory reset","write":{"ubus":{"oem.updated":["factoryReset"]}}})
        self.assertEqual(sha((json.dumps(acl,indent=2)+"\n").encode()),delta["changed"][ACL]["after"])
        print("EXACT_PASSWORD_APP_AND_REVERSED_ACL=PASS; HISTORICAL_HTTPS=REUSED; FRESH_HTTPS=NOT_RUN")
