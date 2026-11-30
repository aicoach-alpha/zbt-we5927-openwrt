"""Scope-specific source checks; not hardware UAT or release clearance."""
import hashlib
import json
import subprocess
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
TRACK='system'
RECORD=json.loads((ROOT / ("docs/PARALLEL_REUSE_" + TRACK.upper() + "_20261120.json")).read_text())
RT=ROOT/"rebuild/veci-v2/packages/veci-v2-runtime"
UI=ROOT/"rebuild/veci-v2/packages/veci-v2-ui"
HTML=(UI/"files/www/veci2/index.html").read_text()
APP=(UI/"files/www/veci2/app.js").read_text()
RMAKE=(RT/"Makefile").read_text()
UMAKE=(UI/"Makefile").read_text()

class ScopeIntegration(unittest.TestCase):
    def test_original_provenance_and_auditable_later_modifications(self):
        # Historical copy verification is immutable: the source at its
        # ORIGINAL Git commit must match the stored digest. Once imported,
        # subsequent reviewed feature commits may legitimately alter it.
        self.assertFalse(RECORD["full_module_verified"])
        self.assertEqual(RECORD["hardware_uat"],"not_run")
        for item in RECORD["reused_byte_identical_sources"]:
            with self.subTest(path=item["path"]):
                digest=hashlib.sha256((ROOT/item["path"]).read_bytes()).hexdigest()
                if digest == item["sha256"]:
                    continue
                if digest == item.get("oem_successor_sha256"):
                    commit=item.get("oem_successor_commit")
                    self.assertIn(commit,{"89f75fd74efb2379f83871919a8b3612d4110981","2f1747961725836e9875cc3a2b4534acf56aba9f","7d1ce7353cdc15ea45eba2fd526a35ddead7ed0d"})
                    subprocess.run(["git","-C",str(ROOT),"merge-base","--is-ancestor",commit,"HEAD"],check=True)
                elif digest == item.get("reviewed_successor_sha256"):
                    commit=item.get("reviewed_successor_commit")
                    self.assertEqual(commit,"04e8058")
                else:
                    self.assertEqual(digest,item.get("merged_successor_sha256"))
                    commit=item.get("merged_successor_commit")
                    self.assertEqual(commit,"61b370d1ef3981a52f9946a2489ca1f192f55007")
                # Require immutable committed bytes, not simply a mutable
                # digest added by this test or guessed from a development tree.
                committed=subprocess.check_output(
                    ["git","-C",str(ROOT),"show",commit+":"+item["path"]])
                self.assertEqual(hashlib.sha256(committed).hexdigest(),digest)
    def test_no_duplicate_ui_ids_and_scripts_load_after_main(self):
        import re
        ids=re.findall(r'\bid="([^"]+)"',HTML)
        self.assertEqual(len(ids),len(set(ids)),set(x for x in ids if ids.count(x)>1))
        app_at=HTML.index('/veci2/app.js"')
        for js in RECORD["reused_byte_identical_sources"]:
            if js["path"].endswith(".js"):
                self.assertGreater(HTML.index('/veci2/'+Path(js["path"]).name+'"'),app_at)
                self.assertIn(Path(js["path"]).name,UMAKE)
                subprocess.run(["node","--check",str(ROOT/js["path"])],check=True,capture_output=True,timeout=7)
    def test_provider_scripts_have_valid_syntax(self):
        for item in RECORD["reused_byte_identical_sources"]:
            p=ROOT/item["path"]
            if "veci2-" in p.name and not p.name.endswith((".json",".js",".awk")):
                subprocess.run(["sh","-n",str(p)],check=True,capture_output=True,timeout=7)
    def test_explicit_source_only_status(self):
        contract=json.loads((ROOT/"rebuild/veci-v2/contracts/veci-v2-rebuild-contract.json").read_text())
        self.assertFalse(contract["flash_authorized"])
        self.assertEqual(len(contract["required_core"]),39)

if __name__=="__main__": unittest.main()
