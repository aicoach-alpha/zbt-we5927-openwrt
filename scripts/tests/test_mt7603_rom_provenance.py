import importlib.util
from pathlib import Path
import tempfile
import unittest
import subprocess

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("mt7603_provenance", ROOT/"rebuild/veci-v2/ci/check-mt7603-rom.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

class RadioProvenance(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        t = Path(self.tmp.name)
        self.checkout, self.build, self.compiled, self.rom = (t/n for n in ("checkout","build","compiled","rom"))
        self.src = self.build/"build_dir/target-mipsel_24kc_musl/linux-ramips_mt76x8/mt76-fixture"
        (self.src/"mt7603").mkdir(parents=True)
        base = self.build/"package/kernel/mt76"
        (base/"patches").mkdir(parents=True)
        (base/"Makefile").write_text("PKG_SOURCE_VERSION:="+mod.PIN+"\n")
        (self.checkout/"source/mt76-patches").mkdir(parents=True)
        for patch, name in zip(mod.PATCHES, ("main.c", "beacon.c")):
            data = f"--- a/mt7603/{name}\n+++ b/mt7603/{name}\n@@ -1 +1 @@\n-old\n+patched\n"
            (self.checkout/"source/mt76-patches"/patch).write_text(data)
            (base/"patches"/patch).write_text(data)
            (self.src/"mt7603"/name).write_text("patched\n")
        patch = mod.PATCHES[2]
        data = "--- a/mt7603/beacon.c\n+++ b/mt7603/beacon.c\n@@ -2 +2 @@\n-old timer\n+patched timer\n"
        (self.checkout/"source/mt76-patches"/patch).write_text(data)
        (base/"patches"/patch).write_text(data)
        (self.src/"mt7603/beacon.c").write_text("patched\npatched timer\n")
        self.rel = Path("lib/modules")/mod.KERNEL/"mt7603e.ko"
        for rom in (self.compiled, self.rom):
            f=rom/self.rel
            f.parent.mkdir(parents=True)
            f.write_bytes(b"fixture module")

    def verify(self):
        return mod.verify(self.checkout,self.build,self.compiled,self.rom)

    def test_exact_source_and_embedded_module(self):
        self.assertEqual(self.verify()["hardware_uat"], "not_run")
        self.assertFalse(self.verify()["flash_allowed"])

    def test_reject_unapplied_patch(self):
        (self.src/"mt7603/main.c").write_text("old\n")
        with self.assertRaises(subprocess.CalledProcessError):
            self.verify()

    def test_reject_driver_drift(self):
        (self.rom/self.rel).write_bytes(b"wrong module")
        with self.assertRaises(ValueError):
            self.verify()

    def test_reject_patch_drift(self):
        (self.build/"package/kernel/mt76/patches"/mod.PATCHES[0]).write_text("wrong patch")
        with self.assertRaises(ValueError):
            self.verify()

    def test_export_is_explicit_review_only_and_unsigned(self):
        workflow=(ROOT/".github/workflows/veci-v2-lab-image.yml").read_text()
        self.assertIn("github.ref == 'refs/heads/review/full-veci-sim-coldstart-20261209' && github.event_name == 'workflow_dispatch' && inputs.export_unsigned_candidate == true",workflow)
        self.assertIn("check-mt7603-rom.py",workflow)
        self.assertIn("MT7603_ROM_PROVENANCE.json",workflow)
        self.assertIn("UNSIGNED LABORATORY IMAGE. DO NOT FLASH.",workflow)

if __name__=="__main__":
    unittest.main()
