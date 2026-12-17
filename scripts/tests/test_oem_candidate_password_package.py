"""Exercise package binding after source receipt review has succeeded."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "rebuild/oem-updated"))
import prebuild_gate


class PasswordPackageBinding(unittest.TestCase):
    def test_manifest_alone_cannot_carry_password_acceptance(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory) / "development-manifest.json"
            manifest.write_text("{}")
            output = io.StringIO()
            argv = ["prebuild_gate.py", "--candidate", str(manifest), str(manifest)]
            with patch.object(sys, "argv", argv), patch.object(
                prebuild_gate, "check_candidate", return_value=({}, [], [])
            ), contextlib.redirect_stdout(output), self.assertRaises(SystemExit):
                prebuild_gate.main()
            self.assertIn("change_password", json.loads(output.getvalue())["blocked_operations"])

    def test_package_match_cannot_approve_a_different_manifest_input(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory) / "development-manifest.json"
            manifest.write_text("{}")
            output = io.StringIO()
            argv = ["prebuild_gate.py", "--candidate", str(manifest), str(manifest)]
            with patch.object(sys, "argv", argv), patch.object(
                prebuild_gate, "check_candidate", return_value=({}, [], [])
            ), patch.object(prebuild_gate, "matches_package", return_value=True), contextlib.redirect_stdout(output):
                with self.assertRaises(SystemExit):
                    prebuild_gate.main()
            self.assertIn("change_password", json.loads(output.getvalue())["blocked_operations"])
