"""Independent configuration evidence and failure-boundary tests."""
import copy,json,sys,unittest,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"rebuild/oem-updated"))
import verify_maintenance_build_config as v

class MaintenanceBuildConfig(unittest.TestCase):
    def setUp(self):
        self.p=ROOT/v.DIR
        self.data=(self.p/"config.zip").read_bytes()
        self.meta=json.loads((self.p/"artifact.json").read_text())
        self.ci=json.loads((self.p/"ci.json").read_text())
        self.feeds=(self.p/"feeds.conf.default").read_text()
    def test_verified_exact_config_and_no_firmware_claim(self):
        self.assertEqual(v.verify_directory(ROOT),json.loads((self.p/"verified.json").read_text()))
        result=v.verify_archive(self.data,self.meta,self.ci,self.feeds)
        self.assertTrue(result["configuration_verified"])
        self.assertFalse(result["firmware_built"])
        self.assertFalse(result["flash_allowed"])
        self.assertEqual(len(result["feeds"]),5)
    def test_every_maintenance_package_is_mandatory(self):
        with zipfile.ZipFile(self.p/"config.zip") as z:
            config=z.read("resolved.config").decode()
        self.assertEqual(v.check_maintenance_config(config),([],[]))
        for package in v.MAINTENANCE_PACKAGES:
            line="CONFIG_PACKAGE_"+package+"=y"
            changed=config.replace(line+"\n","# CONFIG_PACKAGE_"+package+" is not set\n")
            self.assertNotEqual(changed,config)
            self.assertIn("CONFIG_PACKAGE_"+package,v.check_maintenance_config(changed)[0])
    def test_rejects_altered_archive_ci_and_feeds(self):
        with self.assertRaises(ValueError):
            v.verify_archive(self.data+b"extra",self.meta,self.ci,self.feeds)
        wrong=copy.deepcopy(self.ci);wrong["headSha"]="0"*40
        with self.assertRaises(ValueError):
            v.verify_archive(self.data,self.meta,wrong,self.feeds)
        wrong=copy.deepcopy(self.ci)
        for step in wrong["jobs"][0]["steps"]:
            if step["name"]=="Compile reviewed OEM lab candidate":step["conclusion"]="success"
        with self.assertRaises(ValueError):
            v.verify_archive(self.data,self.meta,wrong,self.feeds)
        with self.assertRaises(ValueError):
            v.verify_archive(self.data,self.meta,self.ci,"")
