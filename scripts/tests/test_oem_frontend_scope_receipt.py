"""Independent frontend source proof tests; fixture-only, never release."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"rebuild/oem-updated"))
from frontend_scope_receipt import (OWNERS, PROOF_PATH, SCHEMA, digest,
                                   exact_substitution, independent_assets, rendered)
from exact_stage_receipt import REFERENCE

class FrontendProof(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        self.asset="files/www/assets/js/chunk-054410f4.4ba087eb.js"
        self.source=OWNERS[self.asset]
        self.old=b'({read(){return "/webapi?op=get_disk"}})'
        self.new=b'({read(){return "/webapi?op=get_disk"}})/* view */'
        self.before=b"var c="+rendered(self.old)+b",s=c.render;"
        self.after=b"var c="+rendered(self.new)+b",s=c.render;"
        self.baseline={"development-manifest.json":"a"*64,self.asset:digest(self.before)}
        self.current=dict(self.baseline);self.current[self.asset]=digest(self.after)
        self.legacy={"source_sha256":{"rebuild/oem-updated/stage_variant.py":"b"*64}}
        p=self.root/self.source;p.parent.mkdir(parents=True);p.write_bytes(self.new)
        self.proof={"schema":SCHEMA,"reference_sha256":REFERENCE,
                    "stager_sha256":"b"*64,"manifest_sha256":"a"*64,
                    "hardware_uat":"not_run","browser_uat":"not_run","flash_allowed":False,
                    "changes":{self.asset:{"source":self.source,
                    "source_before":digest(self.old),"source_after":digest(self.new),
                    "asset_before":digest(self.before),"asset_after":digest(self.after)}}}
        self.write()

    def write(self):
        p=self.root/PROOF_PATH;p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(json.dumps(self.proof))

    def test_exact_substitution_only(self):
        self.assertTrue(exact_substitution(self.before,self.after,self.old,self.new))
        self.assertFalse(exact_substitution(self.before,self.after+b";",self.old,self.new))
        self.assertFalse(exact_substitution(self.before+self.before,self.after+self.before,self.old,self.new))

    def test_independent_view_keeps_scope(self):
        self.assertEqual(independent_assets(self.root,self.baseline,self.current,self.legacy),{self.asset})

    def test_own_scope_and_source_drift_rejected(self):
        self.legacy["source_sha256"][self.source]=digest(self.old)
        self.assertFalse(independent_assets(self.root,self.baseline,self.current,self.legacy))
        del self.legacy["source_sha256"][self.source]
        (self.root/self.source).write_bytes(b"changed")
        self.assertFalse(independent_assets(self.root,self.baseline,self.current,self.legacy))

    def test_manifest_shared_asset_and_invalid_proof_rejected(self):
        self.current["development-manifest.json"]="c"*64
        self.assertFalse(independent_assets(self.root,self.baseline,self.current,self.legacy))
        self.current["development-manifest.json"]="a"*64
        self.current["files/www/assets/js/app.d4300432.js"]="d"*64
        self.assertFalse(independent_assets(self.root,self.baseline,self.current,self.legacy))
        del self.current["files/www/assets/js/app.d4300432.js"]
        self.proof["flash_allowed"]=True;self.write()
        self.assertFalse(independent_assets(self.root,self.baseline,self.current,self.legacy))

    def test_removed_asset_with_modified_proof_rejected(self):
        del self.current[self.asset]
        self.proof["changes"][self.asset]["asset_after"]=None
        self.write()
        self.assertFalse(independent_assets(self.root,self.baseline,self.current,self.legacy))
