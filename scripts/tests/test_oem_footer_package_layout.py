"""Special entries and directory permissions belong to the staged package comparison."""
import os
import socket
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "rebuild/oem-updated"))
from verify_footer_stage import package_modes


class FooterPackageLayout(unittest.TestCase):
    def test_empty_directory_and_mode_differences(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            original = package_modes(root)
            directory = root / "extra"
            directory.mkdir(mode=0o700)
            added = package_modes(root)
            self.assertNotEqual(original, added)
            directory.chmod(0o755)
            self.assertNotEqual(added, package_modes(root))

    def test_fifo_socket_and_symbolic_link_rejected(self):
        with tempfile.TemporaryDirectory() as tmp, socket.socket(socket.AF_UNIX) as sock:
            root = Path(tmp)
            entry = root / "extra"
            for kind in ("fifo", "socket", "link"):
                with self.subTest(kind=kind):
                    if kind == "fifo":
                        os.mkfifo(entry)
                    elif kind == "socket":
                        sock.bind(str(entry))
                    else:
                        entry.symlink_to(root, target_is_directory=True)
                    with self.assertRaises(ValueError):
                        package_modes(root)
                    entry.unlink()

    def test_package_root_link_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            link = root / "package"
            link.symlink_to(root, target_is_directory=True)
            with self.assertRaises(ValueError):
                package_modes(link)
