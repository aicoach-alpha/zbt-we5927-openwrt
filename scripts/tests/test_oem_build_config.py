import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"rebuild/oem-updated"))
from check_build_config import check,REQUIRED,TARGET
class BuildConfig(unittest.TestCase):
 def test_resolved_config_contract(self):
  base="\n".join(sorted(k+"=y" for k in TARGET|{"CONFIG_PACKAGE_"+p for p in REQUIRED}))
  self.assertEqual(check(base),([],[]))
  self.assertIn("CONFIG_PACKAGE_coreutils-timeout",check(base.replace("CONFIG_PACKAGE_coreutils-timeout=y","CONFIG_PACKAGE_coreutils-timeout=m"))[0])
  self.assertIn("CONFIG_PACKAGE_luci-app-firewall",check(base+"\nCONFIG_PACKAGE_luci-app-firewall=y")[1])
  self.assertIn("CONFIG_PACKAGE_uspot",check(base+"\nCONFIG_PACKAGE_uspot=y")[1])
  self.assertIn("CONFIG_BUSYBOX_CONFIG_PING6",check(base+"\nCONFIG_BUSYBOX_CUSTOM=y")[0])
  with self.assertRaises(ValueError):check(base+"\nCONFIG_PACKAGE_coreutils-timeout=m")


 def test_exact_device_and_conflicting_disabled_assignments(self):
  base="\n".join(sorted(k+"=y" for k in TARGET|{"CONFIG_PACKAGE_"+p for p in REQUIRED}))
  for extra in ("CONFIG_TARGET_ramips_mt76x8_DEVICE_other_board","CONFIG_TARGET_MULTI_PROFILE","CONFIG_TARGET_ALL_PROFILES"):
   self.assertIn(extra,check(base+"\n"+extra+"=y")[1])
  for line in ("# CONFIG_PACKAGE_rpcd is not set","CONFIG_PACKAGE_rpcd=y"):
   with self.assertRaises(ValueError):check(base+"\n"+line)
  self.assertEqual(check(base+"\n# CONFIG_PACKAGE_luci is not set"),([],[]))

 def test_required_device_and_runtime_packages_are_builtin(self):
  base="\n".join(sorted(k+"=y" for k in TARGET|{"CONFIG_PACKAGE_"+p for p in REQUIRED}))
  for pkg in ("kmod-mt7603","wpad-basic-mbedtls","kmod-usb-net-rndis","kmod-usb-serial-option","odhcp6c","odhcpd-ipv6only","dropbear","rpcd-mod-rpcsys"):
   key="CONFIG_PACKAGE_"+pkg
   with self.subTest(package=pkg):
    self.assertIn(key,check(base.replace(key+"=y","# "+key+" is not set"))[0])
    self.assertIn(key,check(base.replace(key+"=y",key+"=m"))[0])
