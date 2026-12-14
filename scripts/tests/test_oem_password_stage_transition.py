"""Validate exact staged app against the historical HTTPS-tested bytes."""
import json,os,hashlib,unittest
from pathlib import Path
from exact_stage_receipt import PROOF,matches_package
from password_stage_transition import APP,ACL,OLD,NEW,DIR
from stage_variant import REPLACEMENTS
ROOT=Path(__file__).resolve().parents[2]
@unittest.skipUnless(os.getenv("VECI_TEST_OEM_STAGED"),"exact staged package required")
class PasswordStageTransition(unittest.TestCase):
    def test_only_reviewed_footer_changes_in_historical_https_app(self):
        pkg=Path(os.environ["VECI_TEST_OEM_STAGED"])
        proof=json.loads((ROOT/PROOF).read_text())
        self.assertTrue(matches_package(pkg,proof))
        delta=json.loads((ROOT/DIR/"stage-delta.json").read_text())
        app=(pkg/APP).read_bytes()
        sha=lambda b:hashlib.sha256(b).hexdigest()
        self.assertEqual(sha(app),NEW)
        for anchor in ('console.log("时区"', 'e.footer_value.splice(5,1,'):
            pair=[(x,y) for x,y in REPLACEMENTS if anchor in x]
            self.assertEqual(len(pair),1)
            old,new=pair[0]
            self.assertEqual(app.count(new.encode()),1)
            app=app.replace(new.encode(),old.encode())
        self.assertEqual(sha(app),OLD)
        self.assertEqual(OLD,delta["changed"][APP]["after"])
        self.assertEqual(sha((pkg/ACL).read_bytes()),delta["changed"][ACL]["after"])
        print("EXACT_PASSWORD_FOOTER_TRANSITION=PASS; HISTORICAL_HTTPS=REUSED; FRESH_HTTPS=NOT_RUN")
