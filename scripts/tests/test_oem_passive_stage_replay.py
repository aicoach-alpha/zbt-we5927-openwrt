"""Synthetic negative fixtures for source-only passive stage replay."""
import json
import shutil
import unittest
from pathlib import Path
import test_oem_expanded_scoped_acceptance as fixture
from adapter_modules import ADAPTER,MODULES as READ_MODULES,assemble as assemble_adapter
from exact_stage_receipt import PROOF
from passive_stage_replay import (REPLAY,LOG_DIR,SCHEMA,CLIENT,CLIENT_SOURCE,
                                  READ_ADAPTER,ELIGIBLE,required_tests,sha,scope_valid)
from stage_modules import STAGER,MODULES,partition,export
from scoped_stage_receipt import DISK,MESH,FIREWALL_DEFAULTS,valid
from prebuild_gate import disk_read_review_valid,check

class PassiveReplay(unittest.TestCase):
    def setUp(self):
        self.f=fixture.ExpandedScopes();self.f.setUp()
        self.addCleanup(self.f.doCleanups);self.root=self.f.root
        self.legacy=json.loads((self.root/DISK.legacy).read_text())
        self.old=(self.root/STAGER).read_bytes()
        self.historical=(self.root/PROOF).read_bytes()
        parts=partition(self.old)
        parts["client"]=parts["client"].replace(b"\n",b"\n        # isolated test fixture\n",1)
        self.write_stager(b"".join(parts.values()))
        self.proof=json.loads(self.historical)
        self.proof["source_stage_sha256"]=sha((self.root/STAGER).read_bytes())
        self.proof["files"][CLIENT]="c"*64
        self.source=self.root/CLIENT_SOURCE;self.source.parent.mkdir(exist_ok=True,parents=True)
        self.source.write_bytes(b"synthetic fixture only")
        self.ids=required_tests(self.root,self.legacy)
        self.log=self.root/LOG_DIR/"disk-read.txt";self.log.parent.mkdir(parents=True)
        # Synthetic logs are used ONLY in this temporary negative-test fixture.
        self.log.write_text("".join(t.split(".")[-1]+" ("+t+") ... ok\n" for t in self.ids)
                            +"\nRan "+str(len(self.ids))+" tests in 0.001s\n\nOK\n")
        self.row={"operations":list(DISK.operations),"exit_code":0,"test_ids":self.ids,
                  "log_sha256":sha(self.log.read_bytes()),"legacy_sha256":sha((self.root/DISK.legacy).read_bytes()),
                  "scoped_sha256":sha((self.root/DISK.receipt).read_bytes())}
        self.receipt={"schema":SCHEMA,"reference_sha256":self.f.ref,"before_source":self.old.decode(),
                      "before_stage_text":self.historical.decode(),"client_source_sha256":sha(self.source.read_bytes()),
                      "changed_assets":[CLIENT],"scopes":{"disk-read":self.row},
                      "hardware_uat":"not_run","browser_uat":"not_run","flash_allowed":False}
        self.write()
    def write_stager(self,data):
        (self.root/STAGER).write_bytes(data)
        if (self.root/MODULES).exists():shutil.rmtree(self.root/MODULES)
        export(data,self.root/MODULES)
    def write(self):
        (self.root/PROOF).write_text(json.dumps(self.proof))
        self.receipt["after_stage_sha256"]=sha((self.root/PROOF).read_bytes())
        (self.root/REPLAY).write_text(json.dumps(self.receipt))
    def disk_valid(self):
        return disk_read_review_valid("get_disk",self.f.acceptance["operations"]["get_disk"],self.f.ref,self.root)
    def test_only_reviewed_passive_scope_reused(self):
        self.assertTrue(self.disk_valid())
        r=self.f.result()
        self.assertTrue(r["get_disk"])
        self.assertFalse(r["get_mesh_topology"])
        self.assertFalse(any(r[op] for op in FIREWALL_DEFAULTS.operations))
        m={"reference_sha256":self.f.ref,"operations":self.f.acceptance["operations"]}
        self.assertIn("get_disk",check(m,self.f.acceptance)[1])
        self.assertNotIn("firewall-defaults",ELIGIBLE)
    def test_missing_replay_and_stale_source_fail(self):
        (self.root/REPLAY).unlink();self.assertFalse(self.disk_valid())
        self.write()
        self.source.write_bytes(b"changed");self.assertFalse(self.disk_valid())
    def test_other_asset_and_shared_stager_fail(self):
        self.proof["files"]["files/www/oem-tools/index.html"]="a"*64
        self.receipt["changed_assets"]=[CLIENT,"files/www/oem-tools/index.html"]
        self.write();self.assertFalse(self.disk_valid())
        self.proof["files"]["files/www/oem-tools/index.html"]=json.loads(self.historical)["files"]["files/www/oem-tools/index.html"]
        self.receipt["changed_assets"]=[CLIENT]
        self.write_stager(b"# shared edit\n"+(self.root/STAGER).read_bytes())
        self.proof["source_stage_sha256"]=sha((self.root/STAGER).read_bytes())
        self.write();self.assertFalse(self.disk_valid())
    def test_failed_or_tampered_test_cannot_reuse(self):
        self.log.write_text(self.log.read_text().replace("... ok","... FAIL",1))
        self.row["log_sha256"]=sha(self.log.read_bytes())
        self.write();self.assertFalse(self.disk_valid())
    def test_changed_own_adapter_scope_still_fails(self):
        part=self.root/READ_MODULES/"get_disk.part"
        part.write_bytes(part.read_bytes().replace(b"\n",b"\n        # changed own group\n",1))
        data=assemble_adapter(self.root/READ_MODULES)
        (self.root/ADAPTER).write_bytes(data)
        self.proof["files"][READ_ADAPTER]=sha(data)
        self.receipt["changed_assets"]=sorted([CLIENT,READ_ADAPTER])
        self.write()
        self.assertTrue(scope_valid(self.root,self.legacy,DISK,self.f.ref,self.proof))
        self.assertFalse(self.disk_valid())
    def test_historical_or_release_claim_rejected(self):
        self.receipt["before_stage_text"]+="\n";self.write();self.assertFalse(self.disk_valid())
        self.receipt["before_stage_text"]=self.historical.decode()
        self.receipt["flash_allowed"]=True;self.write();self.assertFalse(self.disk_valid())

class ExpansionInputs(unittest.TestCase):
    def test_imei_compatibility_copy_must_be_identical(self):
        import tempfile
        from types import SimpleNamespace
        from passive_stage_replay import check_extra_inputs,sha
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            native="source/we5927-lte/files/usr/sbin/we5927-lte"
            compat="files/usr/sbin/we5927-lte"
            data=b"reviewed native fixture"
            for n in (native,compat):
                p=root/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
            legacy={"source_sha256":{native:sha(data)}}
            scope=SimpleNamespace(name="imei")
            check_extra_inputs(root,legacy,scope)
            (root/compat).write_bytes(b"drift")
            with self.assertRaises(ValueError):check_extra_inputs(root,legacy,scope)
            (root/compat).unlink()
            with self.assertRaises(ValueError):check_extra_inputs(root,legacy,scope)
    def test_dashboard_depends_on_client_and_has_extra_test(self):
        from passive_stage_replay import CLIENT_DEPENDENT,EXTRA_TESTS
        self.assertIn("dashboard-current",CLIENT_DEPENDENT)
        self.assertEqual(len(EXTRA_TESTS["dashboard-current"]),1)
        self.assertIn("ClientInventory",EXTRA_TESTS["dashboard-current"][0])
    def test_older_monitor_has_exact_migrated_baseline(self):
        import tempfile
        from passive_stage_replay import historical_stage_hash,MONITOR_BASELINE_PROOF
        from scoped_stage_receipt import MONITOR
        from oem_receipt_fixture import baseline_root
        import shutil
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/MONITOR.receipt;p.parent.mkdir(parents=True)
            shutil.copyfile(baseline_root()/MONITOR.receipt,p)
            self.assertEqual(historical_stage_hash(root,{"source_sha256":{}},MONITOR),MONITOR_BASELINE_PROOF)
            p.write_bytes(p.read_bytes()+b"\n")
            with self.assertRaises(ValueError):historical_stage_hash(root,{"source_sha256":{}},MONITOR)
    def test_atomic_evidence_and_cancel_exit(self):
        import tempfile,signal
        from passive_stage_replay import write_receipt,terminate
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            write_receipt(root,{"scopes":{"passed":True}})
            write_receipt(root,{"scopes":{"passed":True,"another":True}})
            self.assertEqual(json.loads((root/"passive-stage-replay.json").read_text())["scopes"],{"passed":True,"another":True})
            self.assertEqual(len(list(root.iterdir())),1)
            with self.assertRaises(SystemExit) as err:terminate(signal.SIGTERM,None)
            self.assertEqual(err.exception.code,143)
