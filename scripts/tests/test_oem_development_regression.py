"""Selection tests: this runner does not participate in release acceptance."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"rebuild/oem-updated"))
import run_development_regression as runner

class DevelopmentSelection(unittest.TestCase):
    def test_policy_assets_select_only_policy_tests(self):
        for path in runner.FIREWALL_VIEWS:
            groups=runner.select({path,"development-manifest.json"})
            self.assertEqual(sum(map(len,groups.values())),5)
            self.assertEqual(set(groups),{"policy_ui_gateway","acl_native","parent_native","mac_native"})
    def test_unknown_common_and_empty_changes_require_review(self):
        for files in (set(),{"development-manifest.json"},{"files/www/cgi-bin/webapi"},
                      set(runner.FIREWALL_VIEWS)|{"files/unknown"}):
            with self.subTest(files=files),self.assertRaises(ValueError):
                runner.select(files)
