"""Source guard: config-only never compiles or publishes a firmware artifact."""
from pathlib import Path
import unittest
P=Path(__file__).resolve().parents[2]/".github/workflows/oem-updated-lab-image.yml"
class ConfigWorkflow(unittest.TestCase):
 def test_explicit_modes_and_gate_order(self):
  s=P.read_text()
  self.assertIn("default: config-only",s)
  self.assertLess(s.index("make defconfig"),s.index("prebuild_gate.py --candidate"))
  self.assertLess(s.index("prebuild_gate.py --candidate"),s.index("make -j2 V=s tools/install"))
  for name in ("Require unchanged candidate source gate before compilation","Compile reviewed OEM lab candidate","Inspect image and report lab-only evidence","Package inspected OEM lab image and checksum","Upload mandatory firmware artifact","Download published firmware for independent byte verification","Require intact downloadable deliverable"):
   self.assertIn("- name: "+name+"\n        if: ${{ inputs.mode == 'lab-build' }}",s)
  self.assertIn("resolved.config",s)
  self.assertIn("feed-commits.txt",s)
  self.assertIn("FIRMWARE_BUILT=NO",s)
