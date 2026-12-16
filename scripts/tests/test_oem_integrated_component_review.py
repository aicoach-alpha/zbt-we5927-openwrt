import copy,json,unittest
from pathlib import Path
from unittest.mock import patch
from integrated_component_review import *
ROOT=Path(__file__).resolve().parents[2]
class IntegratedComponents(unittest.TestCase):
    def test_exact_source_and_denials(self):
        stage=json.loads((ROOT/PROOF).read_text());ops=verified(ROOT,stage)
        self.assertEqual(len(ops),36)
        reg=json.loads((ROOT/"rebuild/oem-updated/operation-acceptance.json").read_text())
        self.assertTrue(all(reg["operations"][op]==row for op,row in ops.items()))
        self.assertNotIn("reset",ops)
        self.assertNotIn("reboot",ops)
        bad=copy.deepcopy(stage);bad["files"]["files/www/cgi-bin/webapi"]="0"*64
        self.assertEqual(verified(ROOT,bad),{})
        for p in (BINDING,DIR+"ci.json",DIR+"legacy/legacy_read.txt","rebuild/oem-updated/stage_variant.py"):
            def digest(f):return "0"*64 if str(f).endswith(p) else sha(f)
            with patch("integrated_component_review.sha",side_effect=digest):
                self.assertEqual(verified(ROOT,stage),{})
        self.assertEqual(verified(ROOT,stage|{"flash_allowed":True}),{})
