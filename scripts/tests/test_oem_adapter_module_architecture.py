"""Module source assembly is a development invariant, not release acceptance."""
import sys
import tempfile
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"rebuild/oem-updated"))
import adapter_modules as m

class AdapterModules(unittest.TestCase):
    def pairs(self):
        return (("read",m.ADAPTER,m.MODULES),("write",m.WRITE_ADAPTER,m.WRITE_MODULES))
    def test_exact_checked_in_adapter_assembly(self):
        for variant,adapter,modules in self.pairs():
            with self.subTest(variant=variant):
                self.assertEqual(m.assemble(ROOT/modules,variant),(ROOT/adapter).read_bytes())
    def test_one_module_change_does_not_change_other_structural_fingerprints(self):
        for variant,adapter,modules in self.pairs():
            data=(ROOT/adapter).read_bytes()
            prefix,parts,suffix=m.partition(data,variant)
            key=next(iter(parts))
            block=parts[key][1]
            revised=data.replace(block,block.replace(b"\n",b"\n        # scoped development edit\n",1),1)
            result=m.impact(data,revised,variant)
            self.assertEqual(result["changed_modules"],[key])
            self.assertEqual(len(result["structurally_unchanged_modules"]),len(parts)-1)
            self.assertFalse(result["flash_allowed"])
    def test_shared_change_requires_all_module_review(self):
        for variant,adapter,_ in self.pairs():
            data=(ROOT/adapter).read_bytes()
            changed=data.replace(b"#!/bin/sh\n",b"#!/bin/sh\n# shared edit\n",1)
            r=m.impact(data,changed,variant)
            self.assertTrue(r["all_modules_require_review"])
            self.assertEqual(r["structurally_unchanged_modules"],[])
    def test_layout_change_requires_all_module_review(self):
        data=(ROOT/m.ADAPTER).read_bytes()
        prefix,parts,suffix=m.partition(data)
        first,second,*rest=list(parts)
        new=prefix+b"".join(parts[k][1] for k in [second,first,*rest])+suffix
        self.assertTrue(m.impact(data,new)["all_modules_require_review"])
    def test_unexpected_file_or_duplicate_or_label_change_rejected(self):
        data=(ROOT/m.ADAPTER).read_bytes()
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"modules";m.export_modules(data,path)
            other=path/"unexpected.part";other.write_bytes(b"")
            with self.assertRaises(ValueError):m.assemble(path)
            other.unlink()
            first=path/"get_sys_version.part";old=first.read_bytes()
            first.write_bytes(old.replace(b"get_sys_version)",b"get_lan_config)",1))
            with self.assertRaises(ValueError):m.assemble(path)
            first.write_bytes(old)
            layout=path/"layout.json";import json
            obj=json.loads(layout.read_text());obj["modules"].append(obj["modules"][0])
            layout.write_text(json.dumps(obj))
            with self.assertRaises(ValueError):m.assemble(path)
    def test_invalid_shell_or_dispatcher_rejected(self):
        data=(ROOT/m.ADAPTER).read_bytes()
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"modules";m.export_modules(data,path)
            p=path/"get_sys_version.part";p.write_bytes(p.read_bytes().replace(b"        ;;\n",b"        if\n        ;;\n"))
            import subprocess
            with self.assertRaises(subprocess.CalledProcessError):m.assemble(path)
        with self.assertRaises(ValueError):m.partition(data.replace(m.START,b'case "$op" in\n',1))

class AdapterDevelopmentSelection(unittest.TestCase):
    def test_only_three_registered_groups_selected(self):
        import adapter_development as d
        names=["get_openvpn_status","get_redirect_dnat","search_ctcode_and_channals"]
        groups,review=d.selection("read",{"all_modules_require_review":False,"changed_modules":names})
        self.assertEqual(set(groups),{"read."+n for n in names})
        self.assertEqual(sum(map(len,groups.values())),3)
        self.assertEqual(review,[])
    def test_unknown_and_shared_change_cannot_use_quick_path(self):
        import adapter_development as d
        for variant,report in [
            ("read",{"all_modules_require_review":True,"changed_modules":["get_openvpn_status"]}),
            ("write",{"all_modules_require_review":False,"changed_modules":["set_acl_rule"]}),
            ("read",{"all_modules_require_review":False,"changed_modules":["get_unknown"]}),
        ]:
            groups,review=d.selection(variant,report)
            self.assertEqual(groups,{})
            self.assertTrue(review)
    def test_no_change_has_no_selected_tests(self):
        import adapter_development as d
        p=d.plan(ROOT,ROOT)
        self.assertEqual(p["groups"],{})
        self.assertEqual(p["requires_review"],[])
        self.assertFalse(p["flash_allowed"])
