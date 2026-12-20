"""Verify the two read-only views in the actual combined OEM staging tree."""
import hashlib
import os
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]

import sys
sys.path.insert(0, str(ROOT / "rebuild/oem-updated"))
from stage_inventory_digest import package_digest

@unittest.skipUnless(os.getenv("VECI_TEST_OEM_STAGED"), "exact stage required")
class CatalogTrafficStaged(unittest.TestCase):
    def test_installed_components(self):
        stage = Path(os.environ["VECI_TEST_OEM_STAGED"])
        for view, asset in (
            ("firmware-view.js", "chunk-25db5b9c.30ea3a80.js"),
            ("traffic-view.js", "chunk-2d0dac93.ea499f5a.js"),
        ):
            with self.subTest(asset=asset):
                source = (ROOT / "rebuild/oem-updated/frontend" / view).read_text().strip()
                installed = (stage / "files/www/assets/js" / asset).read_text()
                self.assertEqual(installed.count(source.replace("/webapi?", "/cgi-bin/webapi?")), 1)
                for op in ("url_upgrade", "online_upgrade_apply", "sysupgrade_execute"):
                    self.assertNotIn("op=" + op, installed)
        manifest = (stage / "development-manifest.json").read_bytes()
        print("STAGED_MANIFEST_SHA256=" + hashlib.sha256(manifest).hexdigest())
        print("STAGED_INVENTORY_SHA256=" + package_digest(stage))
