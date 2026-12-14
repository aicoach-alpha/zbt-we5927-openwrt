"""Byte-exact stager modules and conservative development impact."""
import sys
import tempfile
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"rebuild/oem-updated"))
import stage_modules as m

class StagerModules(unittest.TestCase):
    def setUp(self):self.source=(ROOT/m.STAGER).read_bytes()
    def test_original_exact(self):
        self.assertEqual(m.assemble(ROOT/m.MODULES),self.source)
    def test_local_patch(self):
        a=m.partition(self.source)
        a["disk"]=a["disk"].replace(b"\n",b"\n        # isolated fixture\n",1)
        r=m.impact(self.source,b"".join(a.values()))
        self.assertEqual(r["changed_modules"],["disk"])
        self.assertEqual(r["expected_changed_assets"],["files/www/assets/js/chunk-054410f4.4ba087eb.js"])
        self.assertFalse(r["requires_shared_review"])
        self.assertTrue(r["actual_restage_required"])
        self.assertFalse(r["flash_allowed"])
    def test_shared_patch(self):
        r=m.impact(self.source,b"# shared fixture\n"+self.source)
        self.assertEqual(r["requires_shared_review"],["shared-prefix"])
    def test_missing_and_invalid_parts(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"parts";m.export(self.source,p)
            f=p/"disk.part";old=f.read_bytes();f.unlink()
            with self.assertRaises(ValueError):m.assemble(p)
            f.write_bytes(old+b"        if\n")
            with self.assertRaises(SyntaxError):m.assemble(p)
    def test_reordered_boundaries_rejected(self):
        a=m.partition(self.source)
        a["disk"],a["ttl"]=a["ttl"],a["disk"]
        with self.assertRaises(ValueError):m.partition(b"".join(a.values()))

    def test_adapter_plan_requires_stage_review(self):
        import adapter_development as d
        from adapter_modules import ADAPTER, MODULES, WRITE_ADAPTER, WRITE_MODULES
        import shutil
        with tempfile.TemporaryDirectory() as tmp:
            r=Path(tmp)
            for source in (ADAPTER,WRITE_ADAPTER,m.STAGER):
                dst=r/source;dst.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(ROOT/source,dst)
            for source in (MODULES,WRITE_MODULES):
                shutil.copytree(ROOT/source,r/source)
            parts=m.partition(self.source)
            parts["disk"]=parts["disk"].replace(b"\n",b"\n        # local patch\n",1)
            candidate=b"".join(parts.values());(r/m.STAGER).write_bytes(candidate)
            m.export(candidate,r/m.MODULES)
            report=d.plan(ROOT,r)
            self.assertTrue(report["staging"]["actual_restage_required"])
            self.assertTrue(report["requires_review"])
            self.assertFalse(report["groups"])

    def test_wifi_regulatory_insertion_is_not_shared_diagnostics_change(self):
        parts=m.partition(self.source)
        if not parts.get("wifi-regulatory"):
            self.fail("missing regulatory module on integration candidate")
        before=dict(parts);before["wifi-regulatory"]=b""
        historical=b"".join(before.values())
        self.assertEqual(m.partition(historical),before)
        report=m.impact(historical,self.source)
        self.assertEqual(report["changed_modules"],["wifi-regulatory"])
        self.assertEqual(report["requires_shared_review"],[])
        self.assertEqual(len(report["expected_changed_assets"]),2)
        changed=dict(parts)
        changed["diagnostics-survey-body"]=changed["diagnostics-survey-body"].replace(b"\n",b"\n        # shared review fixture\n",1)
        self.assertEqual(m.impact(self.source,b"".join(changed.values()))["requires_shared_review"],["diagnostics-survey-body"])
