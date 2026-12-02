import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "rebuild/oem-updated"))
from verify_rom_payload import timeout_provider


class TimeoutProvider(unittest.TestCase):
    def test_rooted_alternatives_and_failures(self):
        with tempfile.TemporaryDirectory() as folder:
            rom = Path(folder)
            binary = rom / "usr/libexec/timeout-gnu"
            binary.parent.mkdir(parents=True)
            link = rom / "usr/bin/timeout"
            link.parent.mkdir()
            link.symlink_to("/usr/libexec/timeout-gnu")
            with self.assertRaisesRegex(ValueError, "missing"):
                timeout_provider(rom)
            binary.write_bytes(bytes.fromhex("7f454c460101") + bytes(12) + bytes.fromhex("0800"))
            binary.chmod(0o755)
            self.assertEqual(timeout_provider(rom)["provider"], "usr/libexec/timeout-gnu")
            binary.chmod(0o644)
            with self.assertRaisesRegex(ValueError, "missing"):
                timeout_provider(rom)
            binary.chmod(0o755)
            binary.write_bytes(b"not an ELF")
            with self.assertRaisesRegex(ValueError, "MIPS"):
                timeout_provider(rom)
            binary.unlink()
            binary.symlink_to("../bin/timeout")
            with self.assertRaisesRegex(ValueError, "loop"):
                timeout_provider(rom)
