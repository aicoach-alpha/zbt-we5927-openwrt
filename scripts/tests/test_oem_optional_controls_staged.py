"""Check initial control state on the shipped supplementary services page."""
import hashlib
import os
from html.parser import HTMLParser
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "rebuild/oem-updated"))
from stage_inventory_digest import package_digest


class Buttons(HTMLParser):
    def __init__(self):
        super().__init__()
        self.controls = {}

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "button" and "id" in attributes:
            self.controls.setdefault(attributes["id"], []).append("disabled" in attributes)


@unittest.skipUnless(os.getenv("VECI_TEST_OEM_STAGED"), "requires staged OEM package")
class OptionalControls(unittest.TestCase):
    def test_profile_changes_require_refresh(self):
        package = Path(os.environ["VECI_TEST_OEM_STAGED"])
        html = Buttons()
        html.feed((package / "files/www/oem-tools/index.html").read_text())
        for name in ("optional-refresh", "vpn-refresh"):
            self.assertEqual(html.controls.get(name), [False], name)
        for name in ("ddns-toggle", "ddns-check", "sqm-toggle", "sqm-save", "vpn-toggle"):
            self.assertEqual(html.controls.get(name), [True], name)
        manifest = (package / "development-manifest.json").read_bytes()
        print("STAGED_MANIFEST_SHA256=" + hashlib.sha256(manifest).hexdigest())
        print("STAGED_INVENTORY_SHA256=" + package_digest(package))
